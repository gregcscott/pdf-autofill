"""Reading patient records through their clinic's canonical field links."""

from collections import defaultdict
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ClinicFieldLink
from app.schemas import PatientSummary


def links_by_schema(session: Session, schema_ids: set[int]) -> dict[int, list[tuple[str, str]]]:
    """(canonical key, source path) links for each clinic schema id."""
    links: dict[int, list[tuple[str, str]]] = defaultdict(list)
    if schema_ids:
        rows = session.execute(
            select(ClinicFieldLink.clinic_schema_id, ClinicFieldLink.canonical_key, ClinicFieldLink.source_path)
            .where(ClinicFieldLink.clinic_schema_id.in_(schema_ids))
        )
        for schema_id, key, path in rows:
            links[schema_id].append((key, path))
    return links


def patient_summary(values: dict[str, Any]) -> PatientSummary:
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
