"""Run with: python -m app.seed  (or `make seed` from the repo root)."""

import argparse

from app.db import SessionLocal
from app.seed.run import DEFAULT_PATIENTS_PER_CLINIC, seed_database


def main() -> None:
    parser = argparse.ArgumentParser(description="Load synthetic clinics and patients.")
    parser.add_argument("--patients", type=int, default=DEFAULT_PATIENTS_PER_CLINIC, help="patients per clinic")
    args = parser.parse_args()

    with SessionLocal() as session:
        result = seed_database(session, args.patients)

    print(f"Canonical fields: {result.canonical_fields}")
    for slug, count in result.clinics.items():
        print(f"{slug}: {count} patients")


if __name__ == "__main__":
    main()
