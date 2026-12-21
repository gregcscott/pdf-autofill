from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_session
from app.models import CanonicalField, Clinic, Patient
from app.schemas import CanonicalFieldOut, ClinicOut

router = APIRouter(tags=["clinics"])


@router.get("/clinics", response_model=list[ClinicOut])
def list_clinics(session: Session = Depends(get_session)) -> list[ClinicOut]:
    counts = (
        select(Patient.clinic_id, func.count().label("n")).group_by(Patient.clinic_id).subquery()
    )
    rows = session.execute(
        select(Clinic, func.coalesce(counts.c.n, 0))
        .outerjoin(counts, counts.c.clinic_id == Clinic.id)
        .order_by(Clinic.name)
    ).all()
    return [ClinicOut(id=c.id, slug=c.slug, name=c.name, patient_count=n) for c, n in rows]


@router.get("/canonical-fields", response_model=list[CanonicalFieldOut])
def list_canonical_fields(session: Session = Depends(get_session)) -> list[CanonicalField]:
    return list(session.scalars(select(CanonicalField).order_by(CanonicalField.position, CanonicalField.key)))
