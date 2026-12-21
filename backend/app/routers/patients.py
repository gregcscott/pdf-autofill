from collections import defaultdict
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_session
from app.mapping import canonical_values
from app.models import ClinicFieldLink, Patient
from app.schemas import PatientDetail, PatientListItem, PatientSummary

router = APIRouter(tags=["patients"])


def _links_by_schema(session: Session, schema_ids: set[int]) -> dict[int, list[tuple[str, str]]]:
    links: dict[int, list[tuple[str, str]]] = defaultdict(list)
    if schema_ids:
        rows = session.execute(
            select(ClinicFieldLink.clinic_schema_id, ClinicFieldLink.canonical_key, ClinicFieldLink.source_path)
            .where(ClinicFieldLink.clinic_schema_id.in_(schema_ids))
        )
        for schema_id, key, path in rows:
            links[schema_id].append((key, path))
    return links


def _summary(values: dict[str, Any]) -> PatientSummary:
    name = values.get("patient.name.full")
    if not name:
        name = " ".join(v for v in (values.get("patient.name.given"), values.get("patient.name.family")) if v) or None
    return PatientSummary(
        name=name,
        birth_date=values.get("patient.birth_date"),
        sex=values.get("patient.sex"),
        payer_name=values.get("coverage.payer_name"),
        member_id=values.get("coverage.member_id"),
        mrn=values.get("patient.mrn"),
    )


@router.get("/patients", response_model=list[PatientListItem])
def list_patients(clinic_id: int = Query(...), session: Session = Depends(get_session)) -> list[PatientListItem]:
    patients = list(session.scalars(select(Patient).where(Patient.clinic_id == clinic_id).order_by(Patient.id)))
    links = _links_by_schema(session, {p.clinic_schema_id for p in patients})
    return [
        PatientListItem(
            id=p.id,
            clinic_id=p.clinic_id,
            summary=_summary(canonical_values(p.data, links[p.clinic_schema_id])),
        )
        for p in patients
    ]


@router.get("/patients/{patient_id}", response_model=PatientDetail)
def get_patient(patient_id: int, session: Session = Depends(get_session)) -> PatientDetail:
    patient = session.get(Patient, patient_id)
    if patient is None:
        raise HTTPException(status_code=404, detail="Patient not found")
    links = _links_by_schema(session, {patient.clinic_schema_id})[patient.clinic_schema_id]
    values = canonical_values(patient.data, links)
    return PatientDetail(
        id=patient.id,
        clinic_id=patient.clinic_id,
        summary=_summary(values),
        data=patient.data,
        canonical=values,
    )
