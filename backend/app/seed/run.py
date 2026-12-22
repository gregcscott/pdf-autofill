"""Load the canonical schema, the two test clinics and their synthetic patients.

Safe to run again: canonical fields are upserted, clinic rows keep their ids, and each clinic's schema, links
and patients are replaced with the same patients (generation is deterministic).
"""

from dataclasses import dataclass

from jsonschema import Draft202012Validator
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import CanonicalField, Clinic, ClinicFieldLink, ClinicSchema, Patient
from app.seed.canonical import CANONICAL_FIELDS
from app.seed.clinics import CLINICS, ClinicDef
from app.seed.people import make_people

DEFAULT_PATIENTS_PER_CLINIC = 25


@dataclass
class SeedResult:
    canonical_fields: int
    clinics: dict[str, int]  # slug -> patient count


def build_records(clinic: ClinicDef, count: int) -> list[dict]:
    """Generate a clinic's patient records and check each one against the clinic's JSON Schema."""
    validator = Draft202012Validator(clinic.json_schema)
    records = [clinic.to_record(p) for p in make_people(clinic.seed, count, clinic.name, clinic.specialties)]
    for n, record in enumerate(records):
        errors = sorted(validator.iter_errors(record), key=lambda e: list(e.path))
        if errors:
            details = "; ".join(f"{'/'.join(map(str, e.path)) or '(root)'}: {e.message}" for e in errors[:5])
            raise ValueError(f"{clinic.slug} patient {n} doesn't match its schema: {details}")
    return records


def upsert_canonical_fields(session: Session) -> int:
    """Insert or update the seeded fields. Fields added in review are left alone."""
    rows = [{**f._asdict(), "position": n, "source": "seed"} for n, f in enumerate(CANONICAL_FIELDS)]
    stmt = insert(CanonicalField).values(rows)
    stmt = stmt.on_conflict_do_update(
        index_elements=[CanonicalField.key],
        set_={c: stmt.excluded[c] for c in ("label", "description", "value_type", "category", "position", "source")},
    )
    session.execute(stmt)
    return len(rows)


def seed_database(session: Session, patients_per_clinic: int = DEFAULT_PATIENTS_PER_CLINIC) -> SeedResult:
    canonical_keys = {f.key for f in CANONICAL_FIELDS}
    for clinic in CLINICS:
        unknown = set(clinic.links) - canonical_keys
        if unknown:
            raise ValueError(f"{clinic.slug} links to unknown canonical fields: {sorted(unknown)}")

    count = upsert_canonical_fields(session)
    result = SeedResult(canonical_fields=count, clinics={})

    for clinic in CLINICS:
        records = build_records(clinic, patients_per_clinic)

        # Keep the clinic row (and its id) so the UI's saved clinic choice survives a reseed. Deleting its
        # schemas removes the old patients and links through ON DELETE CASCADE.
        row = session.scalar(select(Clinic).where(Clinic.slug == clinic.slug))
        if row is None:
            row = Clinic(slug=clinic.slug, name=clinic.name)
            session.add(row)
        row.name = clinic.name
        session.flush()
        session.execute(delete(ClinicSchema).where(ClinicSchema.clinic_id == row.id))
        session.expire(row, ["schemas"])

        schema = ClinicSchema(clinic_id=row.id, version=1, json_schema=clinic.json_schema)
        schema.links.extend(
            ClinicFieldLink(canonical_key=key, source_path=path) for key, path in clinic.links.items()
        )
        session.add(schema)
        session.flush()

        session.add_all(Patient(clinic_id=row.id, clinic_schema_id=schema.id, data=r) for r in records)
        result.clinics[clinic.slug] = len(records)

    session.commit()
    return result
