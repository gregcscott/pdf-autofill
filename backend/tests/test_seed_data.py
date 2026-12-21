"""Seed data checks that don't need a database."""

import re

import pytest

from app.mapping import canonical_values, parse_path
from app.seed.canonical import CANONICAL_FIELDS
from app.seed.clinics import CLINICS
from app.seed.people import EDGE_CASE_NAMES, is_valid_npi, make_people, npi_check_digit
from app.seed.run import build_records

CANONICAL_KEYS = {f.key for f in CANONICAL_FIELDS}
COUNT = 25
ALWAYS_PRESENT = [
    "patient.name.full",
    "patient.name.given",
    "patient.name.family",
    "patient.birth_date",
    "patient.sex",
    "coverage.payer_name",
    "coverage.member_id",
    "prescriber.name.full",
    "prescriber.npi",
    "diagnosis.primary.icd10",
]


def test_canonical_keys_are_unique_and_well_formed():
    keys = [f.key for f in CANONICAL_FIELDS]
    assert len(keys) == len(set(keys))
    for f in CANONICAL_FIELDS:
        assert re.fullmatch(r"[a-z0-9_]+(\.[a-z0-9_]+)+", f.key), f.key
        assert f.category in {"patient", "coverage", "prescriber", "diagnosis", "request"}
        assert f.value_type in {"string", "date", "phone", "email", "code", "text"}


def test_npi_check_digit_matches_known_example():
    # 1234567893 is the example NPI that CMS publishes for check-digit calculation.
    assert npi_check_digit("123456789") == "3"
    assert is_valid_npi("1234567893")
    assert not is_valid_npi("1234567890")


def test_generation_is_deterministic():
    assert make_people(7, 10, "X") == make_people(7, 10, "X")
    assert make_people(7, 10, "X") != make_people(8, 10, "X")


@pytest.mark.parametrize("clinic", CLINICS, ids=lambda c: c.slug)
def test_records_match_schema_and_links_resolve(clinic):
    records = build_records(clinic, COUNT)  # raises if any record doesn't match the clinic's JSON Schema
    assert len(records) == COUNT
    assert set(clinic.links) <= CANONICAL_KEYS
    for path in clinic.links.values():
        parse_path(path)

    values = [canonical_values(r, clinic.links.items()) for r in records]
    for v in values:
        for key in ALWAYS_PRESENT:
            assert v.get(key), f"{clinic.slug}: {key} missing"
        assert is_valid_npi(v["prescriber.npi"])
        assert re.fullmatch(r"\d{2}/\d{2}/\d{4}", v["patient.birth_date"])

    # Every link finds a value in at least one patient, so no link points at a misspelled path.
    for key in clinic.links:
        assert any(key in v for v in values), f"{clinic.slug}: no patient has {key}"


@pytest.mark.parametrize("clinic", CLINICS, ids=lambda c: c.slug)
def test_edge_cases_are_present(clinic):
    values = [canonical_values(r, clinic.links.items()) for r in build_records(clinic, COUNT)]
    names = {v["patient.name.full"] for v in values}
    for given, _, family, _ in EDGE_CASE_NAMES:
        assert f"{given} {family}" in names
    assert any("patient.name.middle" not in v for v in values)
    assert any("patient.email" not in v for v in values)
    assert any("coverage.group_number" not in v for v in values)
    assert any("coverage.secondary.member_id" in v for v in values)
    assert any("diagnosis.secondary.icd10" in v for v in values)


def test_both_clinic_shapes_give_the_same_canonical_values():
    """The same person stored in either clinic's shape reads back identically through the links."""
    clinic_a, clinic_b = CLINICS
    for person in make_people(99, COUNT, "Shared Practice"):
        a = canonical_values(clinic_a.to_record(person), clinic_a.links.items())
        b = canonical_values(clinic_b.to_record(person), clinic_b.links.items())
        assert a == b


def test_emails_are_ascii_and_keep_accented_letters():
    people = make_people(1101, COUNT, "X")
    jose = next(p for p in people if p.given == "José")
    assert jose.email == "jose.nunezpena@example.com"
    assert all(p.email.isascii() for p in people if p.email)
