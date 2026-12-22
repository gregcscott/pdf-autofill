"""Autofill (PLAN.md §5): look up a patient's values for a template's fields, then fill the PDF with the final values.

Plain functions with no HTTP code, so a worker can run them later (M6). Nothing about a fill is saved: no PDF,
values or edits. No LLM is involved.

Values go in exactly as stored (§3.1): no formatting or transforms until mapping expressions (M4). In v1 the user
ticks checkboxes and radio buttons, so the record's value for those is only shown as a hint. A dropdown is filled
only when the value exactly matches one of its options.
"""

import json
import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.fill.pdf import FieldFill, FilledPdf, fill_pdf
from app.ingest.extract import PageGeometry
from app.mapping import resolve_path
from app.models import CanonicalField, Patient, Template, TemplateField, TemplateStatus
from app.patient_data import links_by_schema, patient_summary
from app.schemas import FillFieldOut, FillPreview, FillTemplateOut, PageOut, PatientListItem, WidgetOut
from app.storage import Storage, cached_pdf

MAX_TEXT_LENGTH = 20_000

# Identify the patient at the top of a continuation sheet, from the form's own final values.
_SHEET_HEADER_KEYS = [
    ("Patient", ["patient.name.full"], ["patient.name.given", "patient.name.family"]),
    ("Date of birth", ["patient.birth_date"], []),
    ("Member ID", ["coverage.member_id"], []),
]


class FillNotFound(LookupError):
    pass


class FillRejected(ValueError):
    """The request can't be filled as sent. The message is shown to the user."""


class InvalidValues(ValueError):
    def __init__(self, problems: list[str]):
        super().__init__(" ".join(problems))
        self.problems = problems


def _ready_template(session: Session, template_id: int) -> Template:
    template = session.get(Template, template_id)
    if template is None:
        raise FillNotFound("Template not found")
    if template.status != TemplateStatus.READY:
        raise FillRejected("Only templates marked ready can be filled. Finish reviewing this one first.")
    return template


def _as_text(value: Any) -> str | None:
    """Values go in as stored. Strings and numbers are used as is; anything else (lists, objects, true/false)
    can't be, until mapping expressions arrive in M4."""
    if isinstance(value, str):
        return value
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return str(value)
    return None


def _field_name(f: TemplateField) -> str:
    return f.label or f.tooltip or f.pdf_field_name


def preview_value(f: TemplateField, raw: Any) -> tuple[str | None, str | None, str | None]:
    """(value, record_value, note) for one field, given the record's value for its canonical field."""
    if raw is None or raw == "" or f.field_type == "signature":
        return None, None, None
    text = _as_text(raw)
    if text is None:
        return None, json.dumps(raw, ensure_ascii=False), "The record holds a list or yes/no value here, which can't go in as is."
    if f.field_type in ("checkbox", "radio"):
        return None, text, None  # the user ticks boxes in v1
    if f.field_type in ("dropdown", "listbox"):
        for option in f.options:
            if text in (option["value"], option["label"]):
                return option["value"], None, None
        if "editable" in f.flags:
            return text, None, None
        return None, text, "The record's value isn't one of this list's options."
    return text, None, None


def build_preview(session: Session, template_id: int, patient_id: int) -> FillPreview:
    """Every field of the template with the value it starts with for this patient. Saves nothing."""
    template = _ready_template(session, template_id)
    patient = session.get(Patient, patient_id)
    if patient is None:
        raise FillNotFound("Patient not found")

    links = links_by_schema(session, {patient.clinic_schema_id})[patient.clinic_schema_id]
    raw_values = {key: resolve_path(patient.data, path) for key, path in links}
    canonical = {c.key: c for c in session.scalars(select(CanonicalField))}
    pages = [PageGeometry.from_json(p) for p in template.pages]

    def view(page: int, rect: list[float]) -> list[float]:
        return pages[page].to_view(rect) if page < len(pages) else rect

    fields = []
    for f in template.fields:
        linked = canonical.get(f.canonical_key) if f.canonical_key else None
        value, record_value, note = preview_value(f, raw_values.get(f.canonical_key) if f.canonical_key else None)
        fields.append(
            FillFieldOut(
                id=f.id,
                number=f.position + 1,
                pdf_field_name=f.pdf_field_name,
                field_type=f.field_type,
                page=f.page,
                widgets=[
                    WidgetOut(page=w["page"], rect=view(w["page"], w["rect"]), export_value=w.get("export_value"))
                    for w in f.widgets
                ],
                label=f.label,
                section=f.section,
                description=f.description,
                canonical_key=f.canonical_key,
                canonical_label=linked.label if linked else None,
                category=linked.category if linked else None,
                options=f.options,
                export_values=f.export_values,
                option_labels=f.option_labels,
                max_len=f.max_len,
                flags=f.flags,
                value=value,
                from_record=value is not None,
                record_value=record_value,
                note=note,
            )
        )

    clean_values = {k: v for k, v in raw_values.items() if v not in (None, "")}
    return FillPreview(
        template=FillTemplateOut(
            id=template.id,
            payer=template.payer,
            name=template.name,
            version=template.version,
            page_count=template.page_count,
            pages=[PageOut(index=n, width=p.width, height=p.height) for n, p in enumerate(pages)],
        ),
        patient=PatientListItem(id=patient.id, clinic_id=patient.clinic_id, summary=patient_summary(clean_values)),
        fields=fields,
    )


def check_values(template: Template, values: dict[int, str | None]) -> dict[str, FieldFill]:
    """Final values by PDF field name. Raises InvalidValues listing every value that can't go in the PDF."""
    by_id = {f.id: f for f in template.fields}
    fills: dict[str, FieldFill] = {}
    problems: list[str] = []
    for field_id, value in values.items():
        f = by_id.get(field_id)
        if f is None:
            problems.append(f"Field id {field_id} isn't part of this template.")
            continue
        if value is None or value == "":
            continue
        where = f"Field {f.position + 1} ({_field_name(f)})"
        if f.field_type == "signature":
            problems.append(f"{where} is a signature, which is always left blank.")
        elif f.field_type in ("checkbox", "radio") and value not in f.export_values:
            problems.append(f"{where}: {value!r} isn't one of its states ({', '.join(f.export_values) or 'none'}).")
        elif (
            f.field_type in ("dropdown", "listbox")
            and "editable" not in f.flags
            and value not in {o["value"] for o in f.options}
        ):
            problems.append(f"{where}: {value!r} isn't one of its options.")
        elif len(value) > MAX_TEXT_LENGTH:
            problems.append(f"{where} is longer than {MAX_TEXT_LENGTH:,} characters.")
        else:
            fills[f.pdf_field_name] = FieldFill(value=value, label=_field_name(f))
    if problems:
        raise InvalidValues(problems)
    return fills


def _sheet_header(template: Template, values: dict[int, str | None]) -> str | None:
    """"Patient: … · Date of birth: …" from the form's own final values, for the top of a continuation sheet."""
    def value_of(key: str) -> str | None:
        return next((v for f in template.fields if f.canonical_key == key and (v := values.get(f.id))), None)

    parts = []
    for caption, whole, pieces in _SHEET_HEADER_KEYS:
        value = next((v for key in whole if (v := value_of(key))), None)
        value = value or " ".join(v for key in pieces if (v := value_of(key)))
        if value:
            parts.append(f"{caption}: {value}")
    return " · ".join(parts) or None


def download_filename(template: Template) -> str:
    base = re.sub(r"[^A-Za-z0-9 ._-]+", "", f"{template.payer} {template.name}").strip()
    base = re.sub(r"\s+", " ", base)[:120] or "form"
    return f"{base} (filled).pdf"


def render_fill(session: Session, storage: Storage, template_id: int, values: dict[int, str | None]) -> FilledPdf:
    """Fill the template with the final values and flatten it. Saves nothing."""
    template = _ready_template(session, template_id)
    fills = check_values(template, values)
    data = cached_pdf(storage, template.storage_key)
    title = f"{template.payer}: {template.name}"
    return fill_pdf(data, fills, title=title, header=_sheet_header(template, values))
