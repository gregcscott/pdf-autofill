from collections import OrderedDict
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile
from sqlalchemy import Integer, cast, func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_session
from app.ingest.extract import PageGeometry
from app.ingest.labeling import Labeler
from app.ingest.render import page_png
from app.ingest.service import DuplicateTemplate, UploadRejected, create_template, get_labeler, run_ingestion
from app.models import CanonicalField, Template, TemplateField, TemplateStatus
from app.samples import sample_form_id, save_answer_key
from app.schemas import (
    AnswerKeySaved,
    PageOut,
    TemplateDetail,
    TemplateFieldOut,
    TemplateFieldUpdate,
    TemplateSummary,
    WidgetOut,
)
from app.storage import Storage, get_storage

router = APIRouter(tags=["templates"])

SessionDep = Annotated[Session, Depends(get_session)]
StorageDep = Annotated[Storage, Depends(get_storage)]
LabelerDep = Annotated[Labeler, Depends(get_labeler)]


# --------------------------------------------------------------------------- helpers


def _pending_proposal(f: TemplateField) -> bool:
    return f.proposed_canonical_field is not None and f.canonical_key is None


def _summary_values(t: Template, counts: tuple[int, int, int, int]) -> dict:
    fields, linked, proposals, reviewed = counts
    return {
        "id": t.id,
        "payer": t.payer,
        "name": t.name,
        "version": t.version,
        "filename": t.filename,
        "status": t.status,
        "pdf_kind": t.pdf_kind,
        "page_count": t.page_count,
        "error": t.error,
        "field_count": fields,
        "linked_count": linked,
        "proposal_count": proposals,
        "reviewed_count": reviewed,
        "created_at": t.created_at,
        "updated_at": t.updated_at,
    }


def _field_out(f: TemplateField, pages: list[PageGeometry]) -> TemplateFieldOut:
    def view(page: int, rect: list[float]) -> list[float]:
        return pages[page].to_view(rect) if page < len(pages) else rect

    return TemplateFieldOut(
        id=f.id,
        number=f.position + 1,
        pdf_field_name=f.pdf_field_name,
        field_type=f.field_type,
        page=f.page,
        rect=view(f.page, f.rect),
        widgets=[
            WidgetOut(page=w["page"], rect=view(w["page"], w["rect"]), export_value=w.get("export_value"))
            for w in f.widgets
        ],
        options=f.options,
        export_values=f.export_values,
        max_len=f.max_len,
        flags=f.flags,
        format_action=f.format_action,
        tooltip=f.tooltip,
        nearby_text=f.nearby_text,
        label=f.label,
        description=f.description,
        section=f.section,
        canonical_key=f.canonical_key,
        proposed_canonical_field=f.proposed_canonical_field,
        option_labels=f.option_labels,
        confidence=f.confidence,
        reviewed=f.reviewed,
    )


def _detail(t: Template) -> TemplateDetail:
    fields = t.fields
    counts = (
        len(fields),
        sum(1 for f in fields if f.canonical_key),
        sum(1 for f in fields if _pending_proposal(f)),
        sum(1 for f in fields if f.reviewed),
    )
    pages = [PageGeometry.from_json(p) for p in t.pages]
    return TemplateDetail(
        **_summary_values(t, counts),
        pages=[PageOut(index=n, width=p.width, height=p.height) for n, p in enumerate(pages)],
        fields=[_field_out(f, pages) for f in fields],
        ingest_meta=t.ingest_meta,
        sample_form_id=sample_form_id(t.sha256),
    )


def _get_template(session: Session, template_id: int) -> Template:
    template = session.get(Template, template_id)
    if template is None:
        raise HTTPException(404, "Template not found")
    return template


# Recently used PDFs, so scrolling through a template's pages doesn't fetch it from storage for every page.
# Keys are content hashes, so entries never go stale.
_pdf_cache: OrderedDict[str, bytes] = OrderedDict()


def _pdf_bytes(storage: Storage, key: str) -> bytes:
    if key in _pdf_cache:
        _pdf_cache.move_to_end(key)
        return _pdf_cache[key]
    data = storage.get(key)
    _pdf_cache[key] = data
    while len(_pdf_cache) > 8:
        _pdf_cache.popitem(last=False)
    return data


# --------------------------------------------------------------------------- endpoints


@router.get("/templates", response_model=list[TemplateSummary])
def list_templates(session: SessionDep, status: str | None = None) -> list[TemplateSummary]:
    counts = (
        select(
            TemplateField.template_id,
            func.count().label("fields"),
            func.count(TemplateField.canonical_key).label("linked"),
            func.count()
            .filter(TemplateField.proposed_canonical_field.is_not(None), TemplateField.canonical_key.is_(None))
            .label("proposals"),
            func.coalesce(func.sum(cast(TemplateField.reviewed, Integer)), 0).label("reviewed"),
        )
        .group_by(TemplateField.template_id)
        .subquery()
    )
    query = (
        select(Template, counts.c.fields, counts.c.linked, counts.c.proposals, counts.c.reviewed)
        .outerjoin(counts, counts.c.template_id == Template.id)
        .order_by(Template.payer, Template.name, Template.version.desc())
    )
    if status:
        query = query.where(Template.status == status)
    return [
        TemplateSummary(**_summary_values(t, (n or 0, linked or 0, proposals or 0, reviewed or 0)))
        for t, n, linked, proposals, reviewed in session.execute(query).all()
    ]


@router.post("/templates", response_model=TemplateDetail, status_code=201)
def upload_template(
    session: SessionDep,
    storage: StorageDep,
    labeler: LabelerDep,
    file: Annotated[UploadFile, File()],
    payer: Annotated[str, Form(max_length=200)],
    name: Annotated[str, Form(max_length=300)],
) -> TemplateDetail:
    """Upload a blank PDF form and ingest it: read its fields and label them. Takes up to a minute or two."""
    data = file.file.read(settings.max_upload_bytes + 1)
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(413, f"The file is larger than {settings.max_upload_bytes // (1024 * 1024)} MB.")
    try:
        template = create_template(
            session, storage, labeler, data=data, filename=file.filename or "form.pdf", payer=payer, name=name
        )
    except UploadRejected as exc:
        raise HTTPException(422, str(exc)) from exc
    except DuplicateTemplate as exc:
        raise HTTPException(
            409, {"message": "This exact PDF is already in the library.", "template_id": exc.template_id}
        ) from exc
    session.refresh(template)
    return _detail(template)


@router.get("/templates/{template_id}", response_model=TemplateDetail)
def get_template(template_id: int, session: SessionDep) -> TemplateDetail:
    return _detail(_get_template(session, template_id))


@router.delete("/templates/{template_id}", status_code=204)
def delete_template(template_id: int, session: SessionDep, storage: StorageDep) -> Response:
    template = _get_template(session, template_id)
    key = template.storage_key
    session.delete(template)
    session.commit()
    storage.delete(key)  # keys are content hashes and sha256 is unique, so no other template uses it
    return Response(status_code=204)


@router.post("/templates/{template_id}/ingest", response_model=TemplateDetail)
def retry_ingestion(
    template_id: int, session: SessionDep, storage: StorageDep, labeler: LabelerDep
) -> TemplateDetail:
    """Run ingestion again on the stored PDF, after a failure."""
    template = _get_template(session, template_id)
    if template.status not in (TemplateStatus.FAILED, TemplateStatus.PROCESSING):
        raise HTTPException(409, "Only failed templates can be ingested again.")
    run_ingestion(session, labeler, template, _pdf_bytes(storage, template.storage_key))
    session.refresh(template)
    return _detail(template)


@router.patch("/templates/{template_id}/fields/{field_id}", response_model=TemplateFieldOut)
def update_field(
    template_id: int, field_id: int, body: TemplateFieldUpdate, session: SessionDep
) -> TemplateFieldOut:
    template = _get_template(session, template_id)
    field = session.get(TemplateField, field_id)
    if field is None or field.template_id != template.id:
        raise HTTPException(404, "Field not found")

    sent = body.model_fields_set
    for name in ("label", "description", "section"):
        if name in sent:
            value = getattr(body, name)
            setattr(field, name, (value or "").strip())
    if "canonical_key" in sent:
        if body.canonical_key is not None:
            if session.get(CanonicalField, body.canonical_key) is None:
                raise HTTPException(422, f"Unknown canonical field: {body.canonical_key}")
            field.proposed_canonical_field = None  # linked to an existing field instead
        field.canonical_key = body.canonical_key
    if "proposed_canonical_field" in sent:  # only null is accepted: rejecting the proposal
        field.proposed_canonical_field = None
    if "option_labels" in sent and body.option_labels is not None:
        field.option_labels = {k: v.strip() for k, v in body.option_labels.items() if k in field.export_values}
    if "reviewed" in sent and body.reviewed is not None:
        field.reviewed = body.reviewed
    session.commit()
    return _field_out(field, [PageGeometry.from_json(p) for p in template.pages])


@router.post("/templates/{template_id}/approve", response_model=TemplateDetail)
def approve_template(template_id: int, session: SessionDep) -> TemplateDetail:
    """Mark a reviewed template ready to fill. Every proposed canonical field needs a decision first."""
    template = _get_template(session, template_id)
    if template.status not in (TemplateStatus.NEEDS_REVIEW, TemplateStatus.READY):
        raise HTTPException(409, "Only a template that has been labeled can be marked ready.")
    pending = [f for f in template.fields if _pending_proposal(f)]
    if pending:
        numbers = ", ".join(str(f.position + 1) for f in pending[:10])
        raise HTTPException(
            409,
            f"{len(pending)} proposed canonical field{'s' if len(pending) != 1 else ''} still need a decision "
            f"(field {numbers}{', …' if len(pending) > 10 else ''}). Approve or reject each one first.",
        )
    for f in template.fields:
        f.reviewed = True
    template.status = TemplateStatus.READY
    session.commit()
    session.refresh(template)
    return _detail(template)


@router.get(
    "/templates/{template_id}/pages/{page}.png",
    response_class=Response,
    responses={200: {"content": {"image/png": {}}}},
)
def page_image(
    template_id: int,
    page: int,
    session: SessionDep,
    storage: StorageDep,
    width: Annotated[int, Query(ge=200, le=2400)] = 1000,
) -> Response:
    template = _get_template(session, template_id)
    if not 0 <= page < template.page_count:
        raise HTTPException(404, "Page not found")
    png = page_png(_pdf_bytes(storage, template.storage_key), page, width)
    # A template's PDF never changes, so its page images don't either.
    return Response(png, media_type="image/png", headers={"Cache-Control": "private, max-age=86400, immutable"})


@router.get("/templates/{template_id}/pdf", response_class=Response, responses={200: {"content": {"application/pdf": {}}}})
def template_pdf(template_id: int, session: SessionDep, storage: StorageDep) -> Response:
    template = _get_template(session, template_id)
    return Response(
        _pdf_bytes(storage, template.storage_key),
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{template.filename}"'},
    )


@router.post("/templates/{template_id}/answer-key", response_model=AnswerKeySaved)
def save_template_answer_key(template_id: int, session: SessionDep) -> AnswerKeySaved:
    """Save a ready sample-form template's links as that form's answer key (samples/answer-keys/)."""
    template = _get_template(session, template_id)
    form_id = sample_form_id(template.sha256)
    if form_id is None:
        raise HTTPException(404, "This PDF isn't one of the sample forms in samples/forms/manifest.json.")
    if template.status != TemplateStatus.READY:
        raise HTTPException(409, "Finish reviewing the template and mark it ready first.")
    try:
        path = save_answer_key(form_id, template)
    except OSError as exc:
        raise HTTPException(503, "samples/ isn't writable from the API here.") from exc
    return AnswerKeySaved(form_id=form_id, path=f"samples/answer-keys/{path.name}", fields=len(template.fields))
