"""Template ingestion: save the PDF, read its fields, label them, store everything for review.

Plain functions with no HTTP code, so a worker can run them when ingestion goes async (M6).
"""

import hashlib
import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.ingest.extract import ExtractedField, ExtractedForm, ExtractionError, extract_form
from app.ingest.labeling import (
    CANONICAL_KEY_PATTERN,
    PROMPT_VERSION,
    AnthropicLabeler,
    CanonicalChoice,
    FieldForLabeling,
    FieldLabel,
    HeuristicLabeler,
    Labeler,
    LabelingError,
    PageRequest,
    PageResult,
)
from app.ingest.render import add_nearby_text, labeling_image
from app.models import CanonicalField, Template, TemplateField, TemplateStatus
from app.pdf.kind import PdfKind, inspect_pdf
from app.seed.canonical import CATEGORIES, VALUE_TYPES
from app.storage import Storage

log = logging.getLogger(__name__)

UNSUPPORTED_KIND_MESSAGES = {
    PdfKind.XFA: (
        "This is an XFA (Adobe LiveCycle) form, which isn't supported. If the payer also publishes a standard "
        "fillable PDF, upload that instead."
    ),
    PdfKind.FLAT: "This PDF has no fillable fields. Forms without fields are planned for a later milestone (M7).",
    PdfKind.SCANNED: (
        "This PDF looks like a scan: it has no fillable fields and no text layer. Scanned forms are planned for a "
        "later milestone (M7)."
    ),
}


class UploadRejected(ValueError):
    """The file can't become a template. The message is shown to the user."""


@dataclass
class DuplicateTemplate(Exception):
    template_id: int


def get_labeler() -> Labeler:
    if settings.llm_mode == "fake":
        return HeuristicLabeler()
    return AnthropicLabeler(settings.llm_model, settings.llm_effort, settings.llm_timeout_seconds)


def canonical_choices(session: Session) -> list[CanonicalChoice]:
    rows = session.scalars(select(CanonicalField).order_by(CanonicalField.position, CanonicalField.key))
    return [CanonicalChoice(r.key, r.label, r.value_type, r.category, r.description) for r in rows]


def create_template(
    session: Session, storage: Storage, labeler: Labeler, *, data: bytes, filename: str, payer: str, name: str
) -> Template:
    """Check and save an uploaded PDF, then ingest it. Raises UploadRejected or DuplicateTemplate."""
    payer, name = payer.strip(), name.strip()
    if not payer or not name:
        raise UploadRejected("Payer and form name are required.")
    if not data.startswith(b"%PDF-"):
        raise UploadRejected("That file isn't a PDF.")

    sha256 = hashlib.sha256(data).hexdigest()
    existing = session.scalar(select(Template.id).where(Template.sha256 == sha256))
    if existing is not None:
        raise DuplicateTemplate(existing)

    try:
        info = inspect_pdf(data)
    except Exception as exc:
        raise UploadRejected("The PDF couldn't be read. It may be damaged or password protected.") from exc
    if info.kind in UNSUPPORTED_KIND_MESSAGES:
        raise UploadRejected(UNSUPPORTED_KIND_MESSAGES[info.kind])

    version = (
        session.scalar(
            select(func.max(Template.version)).where(Template.payer == payer, Template.name == name)
        )
        or 0
    ) + 1
    # Save the PDF before anything slow or fallible, so a failed ingestion can be retried without re-uploading.
    storage_key = f"templates/{sha256}.pdf"
    storage.put(storage_key, data)
    template = Template(
        payer=payer,
        name=name,
        version=version,
        filename=_safe_filename(filename),
        sha256=sha256,
        pdf_kind=info.kind.value,
        status=TemplateStatus.PROCESSING,
        storage_key=storage_key,
        page_count=info.pages,
    )
    session.add(template)
    session.commit()

    run_ingestion(session, labeler, template, data)
    return template


def run_ingestion(session: Session, labeler: Labeler, template: Template, data: bytes) -> None:
    """Extract and label the fields, replacing any earlier ones. Leaves the template needs_review or failed."""
    template.status = TemplateStatus.PROCESSING
    template.error = None
    session.execute(delete(TemplateField).where(TemplateField.template_id == template.id))
    session.expire(template, ["fields"])
    session.commit()

    try:
        form = extract_form(data)
        add_nearby_text(data, form.fields)
    except ExtractionError as exc:
        return _fail(session, template, str(exc))
    except Exception:
        log.exception("Field extraction failed for template %s", template.id)
        return _fail(session, template, "The form's fields couldn't be read.")
    if not form.fields:
        return _fail(session, template, "No fillable fields were found.")

    template.pages = [p.as_json() for p in form.pages]
    template.page_count = len(form.pages)
    rows = [field_row(n, f) for n, f in enumerate(form.fields)]
    template.fields.extend(rows)
    session.commit()  # the structure is kept even if labeling fails

    log.info("Template %s (%s: %s): read %d fields from %d pages", template.id, template.payer, template.name,
             len(rows), len(form.pages))
    canonical = canonical_choices(session)
    try:
        results, meta = label_form(labeler, f"{template.payer}: {template.name}", data, form, canonical)
    except LabelingError as exc:
        return _fail(session, template, f"Labeling failed. {exc}")

    apply_labels(rows, results, {c.key for c in canonical})
    template.ingest_meta = meta
    template.status = TemplateStatus.NEEDS_REVIEW
    session.commit()
    log.info("Template %s: ready for review", template.id)


def label_form(
    labeler: Labeler, form_title: str, data: bytes, form: ExtractedForm, canonical: list[CanonicalChoice]
) -> tuple[dict[int, PageResult], dict[str, Any]]:
    """Label every page that has fields, pages concurrently. Raises LabelingError naming the pages that failed."""
    started = time.monotonic()
    numbered = list(enumerate(form.fields, start=1))
    requests = []
    for page_index in sorted({f.page for f in form.fields}):
        on_page = [(n, f) for n, f in numbered if f.page == page_index]
        requests.append(
            PageRequest(
                form_title=form_title,
                page_index=page_index,
                page_count=len(form.pages),
                image_png=labeling_image(data, form.pages[page_index], page_index, on_page),
                fields=[
                    FieldForLabeling(
                        number=n,
                        field_type=f.field_type,
                        pdf_field_name=f.pdf_field_name,
                        tooltip=f.tooltip,
                        nearby_text=f.nearby_text,
                        export_values=f.export_values,
                        options=[o["label"] for o in f.options],
                        max_len=f.max_len,
                        flags=f.flags,
                    )
                    for n, f in on_page
                ],
            )
        )

    log.info(
        "%s: labeling %d fields on %d pages with %s (%d at a time)",
        form_title, len(form.fields), len(requests), _describe(labeler), settings.llm_page_concurrency,
    )

    def label_page(r: PageRequest) -> PageResult:
        where = f"{form_title}: page {r.page_index + 1}/{len(form.pages)}"
        log.info("%s: sending %d fields", where, len(r.fields))
        page_started = time.monotonic()
        try:
            result = labeler.label_page(r, canonical)
        except Exception as exc:
            log.warning("%s: failed after %.1fs: %s", where, time.monotonic() - page_started, exc)
            raise
        u = result.usage
        log.info(
            "%s: done in %.1fs, %d labels, %d links, %d proposals; tokens in %s (cache read %s), out %s",
            where, time.monotonic() - page_started, len(result.labels.fields),
            sum(1 for f in result.labels.fields if f.canonical_field),
            sum(1 for f in result.labels.fields if f.proposed_canonical_field),
            f"{u.get('input_tokens', 0):,}", f"{u.get('cache_read_input_tokens', 0):,}",
            f"{u.get('output_tokens', 0):,}",
        )
        return result

    results: dict[int, PageResult] = {}
    errors: list[str] = []
    with ThreadPoolExecutor(max_workers=max(1, settings.llm_page_concurrency)) as pool:
        futures = {r.page_index: pool.submit(label_page, r) for r in requests}
        for page_index, future in futures.items():
            try:
                results[page_index] = future.result()
            except LabelingError as exc:
                errors.append(f"Page {page_index + 1}: {exc}")
            except Exception as exc:
                log.exception("Labeling page %s failed", page_index + 1)
                errors.append(f"Page {page_index + 1}: unexpected error ({type(exc).__name__}).")
    if errors:
        log.warning("%s: labeling failed on %d of %d pages", form_title, len(errors), len(requests))
        raise LabelingError(" ".join(errors))

    usage: dict[str, int] = {}
    for r in results.values():
        for k, v in r.usage.items():
            usage[k] = usage.get(k, 0) + v
    meta = {
        "labeler": labeler.name,
        "model": next((r.model for r in results.values() if r.model), ""),
        "prompt_version": PROMPT_VERSION,
        "pages_labeled": len(results),
        "seconds": round(time.monotonic() - started, 1),
        "usage": usage,
    }
    log.info(
        "%s: labeled %d pages in %.1fs; tokens in %s (cache read %s), out %s",
        form_title, len(results), meta["seconds"], f"{usage.get('input_tokens', 0):,}",
        f"{usage.get('cache_read_input_tokens', 0):,}", f"{usage.get('output_tokens', 0):,}",
    )
    return results, meta


def _describe(labeler: Labeler) -> str:
    model, effort = getattr(labeler, "model", ""), getattr(labeler, "effort", "")
    return " ".join(x for x in (labeler.name, model, f"effort {effort}" if effort else "") if x)


def apply_labels(rows: list[TemplateField], results: dict[int, PageResult], canonical_keys: set[str]) -> None:
    by_number: dict[int, FieldLabel] = {}
    for result in results.values():
        for label in result.labels.fields:
            by_number.setdefault(label.number, label)

    for n, row in enumerate(rows, start=1):
        label = by_number.get(n)
        if label is None:  # the model skipped it: leave it for the reviewer
            row.label = row.tooltip or ""
            row.confidence = 0.0
            continue
        row.label = label.label.strip()
        row.description = label.description.strip()
        row.section = label.section.strip()
        row.confidence = None if label.confidence is None else min(1.0, max(0.0, label.confidence))
        row.canonical_key = label.canonical_field if label.canonical_field in canonical_keys else None
        row.option_labels = {
            o.export_value: o.label for o in label.option_labels if o.export_value in row.export_values
        }
        proposal = label.proposed_canonical_field
        if proposal is not None and row.canonical_key is None:
            if proposal.key in canonical_keys:  # proposed something that already exists: just link it
                row.canonical_key = proposal.key
            elif valid_new_canonical(proposal.key, proposal.category, proposal.value_type):
                row.proposed_canonical_field = proposal.model_dump()


def valid_new_canonical(key: str, category: str, value_type: str) -> bool:
    return bool(re.fullmatch(CANONICAL_KEY_PATTERN, key)) and category in CATEGORIES and value_type in VALUE_TYPES


def field_row(position: int, f: ExtractedField) -> TemplateField:
    return TemplateField(
        position=position,
        pdf_field_name=f.pdf_field_name,
        field_type=f.field_type,
        page=f.page,
        rect=f.rect,
        widgets=[{"page": w.page, "rect": w.rect, "export_value": w.export_value} for w in f.widgets],
        options=f.options,
        export_values=f.export_values,
        max_len=f.max_len,
        flags=f.flags,
        format_action=f.format_action,
        tooltip=f.tooltip,
        nearby_text=f.nearby_text,
    )


def _fail(session: Session, template: Template, message: str) -> None:
    template.status = TemplateStatus.FAILED
    template.error = message
    session.commit()
    log.warning("Template %s: ingestion failed: %s", template.id, message)


def _safe_filename(filename: str) -> str:
    name = filename.replace("\\", "/").rsplit("/", 1)[-1].strip()
    return name[:300] or "form.pdf"
