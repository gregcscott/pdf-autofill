from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Clinic, ClinicFieldLink, ClinicSchema, Patient
from app.seed.clinics import CLINICS
from app.seed.run import seed_database


def _snapshot(session: Session) -> dict:
    return {
        "clinic_ids": dict(session.execute(select(Clinic.slug, Clinic.id)).all()),
        "schemas": session.scalar(select(func.count()).select_from(ClinicSchema)),
        "links": session.scalar(select(func.count()).select_from(ClinicFieldLink)),
        "patients": session.scalar(select(func.count()).select_from(Patient)),
        "first_records": [p.data for p in session.scalars(select(Patient).order_by(Patient.clinic_id, Patient.id))][:3],
    }


def test_reseeding_replaces_data_and_keeps_clinic_ids(engine, seeded):
    with Session(engine) as session:
        before = _snapshot(session)
        seed_database(session)
    with Session(engine) as session:
        after = _snapshot(session)

    assert after == before
    assert before["schemas"] == len(CLINICS)
    assert before["links"] == sum(len(c.links) for c in CLINICS)
    assert before["patients"] == 25 * len(CLINICS)
