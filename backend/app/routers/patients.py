from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_session
from app.mapping import canonical_values
from app.models import Patient
from app.patient_data import links_by_schema, patient_summary
from app.schemas import PatientDetail, PatientListItem

router = APIRouter(tags=["patients"])


@router.get("/patients", response_model=list[PatientListItem])
def list_patients(clinic_id: int = Query(...), session: Session = Depends(get_session)) -> list[PatientListItem]:
    patients = list(session.scalars(select(Patient).where(Patient.clinic_id == clinic_id).order_by(Patient.id)))
    links = links_by_schema(session, {p.clinic_schema_id for p in patients})
    return [
        PatientListItem(
            id=p.id,
            clinic_id=p.clinic_id,
            summary=patient_summary(canonical_values(p.data, links[p.clinic_schema_id])),
        )
        for p in patients
    ]


@router.get("/patients/{patient_id}", response_model=PatientDetail)
def get_patient(patient_id: int, session: Session = Depends(get_session)) -> PatientDetail:
    patient = session.get(Patient, patient_id)
    if patient is None:
        raise HTTPException(status_code=404, detail="Patient not found")
    links = links_by_schema(session, {patient.clinic_schema_id})[patient.clinic_schema_id]
    values = canonical_values(patient.data, links)
    return PatientDetail(
        id=patient.id,
        clinic_id=patient.clinic_id,
        summary=patient_summary(values),
        data=patient.data,
        canonical=values,
    )
