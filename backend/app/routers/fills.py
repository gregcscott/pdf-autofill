"""Fill a template for a patient. Nothing about a fill is saved: no PDF, values or edits (PLAN.md §3)."""

from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from app.db import get_session
from app.fill.pdf import FillError
from app.fill.service import (
    FillNotFound,
    FillRejected,
    InvalidValues,
    build_preview,
    download_filename,
    render_fill,
)
from app.models import Template
from app.schemas import FillPdfRequest, FillPreview, FillPreviewRequest
from app.storage import Storage, get_storage

router = APIRouter(tags=["fills"])

SessionDep = Annotated[Session, Depends(get_session)]
StorageDep = Annotated[Storage, Depends(get_storage)]


@router.post("/fills/preview", response_model=FillPreview)
def preview_fill(body: FillPreviewRequest, session: SessionDep) -> FillPreview:
    """Every field of a ready template, with the value it starts with for this patient. Saves nothing."""
    try:
        return build_preview(session, body.template_id, body.patient_id)
    except FillNotFound as exc:
        raise HTTPException(404, str(exc)) from exc
    except FillRejected as exc:
        raise HTTPException(409, str(exc)) from exc


@router.post(
    "/fills/pdf",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}, "description": "The filled, flattened PDF"}},
)
def fill_pdf(body: FillPdfRequest, session: SessionDep, storage: StorageDep) -> Response:
    """Fill a ready template with the final values and return the flattened PDF. Saves nothing.

    The X-Continued-Fields header counts the fields whose text didn't fit and is printed in full on a
    continuation sheet at the end."""
    try:
        filled = render_fill(session, storage, body.template_id, body.values)
    except FillNotFound as exc:
        raise HTTPException(404, str(exc)) from exc
    except FillRejected as exc:
        raise HTTPException(409, str(exc)) from exc
    except InvalidValues as exc:
        raise HTTPException(422, str(exc)) from exc
    except FillError as exc:
        raise HTTPException(500, str(exc)) from exc
    filename = download_filename(session.get(Template, body.template_id))
    return Response(
        filled.data,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"attachment; filename=\"{filename}\"; filename*=UTF-8''{quote(filename)}",
            "Cache-Control": "no-store",
            "X-Continued-Fields": str(len(filled.continued)),
            "X-Page-Count": str(filled.page_count),
        },
    )
