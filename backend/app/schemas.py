"""API request and response models."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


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
    source: str  # "seed" or "review"


class CanonicalFieldCreate(BaseModel):
    """Approve a proposed canonical field. With template_field_id, that field (and any other field of the same
    template proposing the same key) is linked to it."""

    key: str = Field(pattern=r"^[a-z0-9_]+(\.[a-z0-9_]+)+$", max_length=128)
    label: str = Field(min_length=1, max_length=200)
    description: str = ""
    value_type: Literal["string", "date", "phone", "email", "code", "text"]
    category: Literal["patient", "coverage", "prescriber", "provider", "diagnosis", "request"]
    template_field_id: int | None = None


# --------------------------------------------------------------------------- templates


class ProposedCanonicalField(BaseModel):
    key: str
    label: str
    description: str
    value_type: str
    category: str


class WidgetOut(BaseModel):
    page: int
    rect: list[float]  # displayed page coordinates in points, origin top left: [x0, y0, x1, y1]
    export_value: str | None = None


class TemplateFieldOut(BaseModel):
    id: int
    number: int  # reading order, starting at 1; the same number tags the field on the labeling image
    pdf_field_name: str
    field_type: str
    page: int
    rect: list[float]  # first widget, displayed coordinates
    widgets: list[WidgetOut]
    options: list[dict[str, str]]
    export_values: list[str]
    max_len: int | None
    flags: list[str]
    format_action: str | None
    tooltip: str | None
    nearby_text: str | None
    label: str
    description: str
    section: str
    canonical_key: str | None
    proposed_canonical_field: ProposedCanonicalField | None
    option_labels: dict[str, str]
    confidence: float | None
    reviewed: bool


class TemplateFieldUpdate(BaseModel):
    """Only the fields sent are changed. Send proposed_canonical_field: null to reject a proposal."""

    label: str | None = None
    description: str | None = None
    section: str | None = None
    canonical_key: str | None = None
    proposed_canonical_field: None = None
    option_labels: dict[str, str] | None = None
    reviewed: bool | None = None


class PageOut(BaseModel):
    index: int
    width: float  # points, as displayed
    height: float


class TemplateSummary(BaseModel):
    id: int
    payer: str
    name: str
    version: int
    filename: str
    status: str  # processing | needs_review | ready | failed
    pdf_kind: str
    page_count: int
    error: str | None
    field_count: int
    linked_count: int
    proposal_count: int
    reviewed_count: int
    created_at: datetime
    updated_at: datetime


class TemplateDetail(TemplateSummary):
    pages: list[PageOut]
    fields: list[TemplateFieldOut]
    ingest_meta: dict[str, Any]
    # The sample form (samples/forms/manifest.json) this PDF is, if any. Such templates can be saved as answer keys.
    sample_form_id: str | None


class AnswerKeySaved(BaseModel):
    form_id: str
    path: str
    fields: int
