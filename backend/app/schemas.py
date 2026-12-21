"""API response models."""

from typing import Any

from pydantic import BaseModel


class ClinicOut(BaseModel):
    id: int
    slug: str
    name: str
    patient_count: int


class PatientSummary(BaseModel):
    """A few canonical values for lists. Read through the clinic's links, so it's the same for every clinic."""

    name: str | None = None
    birth_date: str | None = None
    sex: str | None = None
    payer_name: str | None = None
    member_id: str | None = None
    mrn: str | None = None


class PatientListItem(BaseModel):
    id: int
    clinic_id: int
    summary: PatientSummary


class PatientDetail(BaseModel):
    id: int
    clinic_id: int
    summary: PatientSummary
    data: dict[str, Any]  # the record exactly as the clinic stores it
    canonical: dict[str, Any]  # canonical key -> value, through the clinic's links


class CanonicalFieldOut(BaseModel):
    key: str
    label: str
    description: str
    value_type: str
    category: str
