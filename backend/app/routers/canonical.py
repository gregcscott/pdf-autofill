from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_session
from app.models import CanonicalField, TemplateField
from app.schemas import CanonicalFieldCreate, CanonicalFieldOut

router = APIRouter(tags=["canonical fields"])

# Fields added in review sort after the seeded ones within their category.
_REVIEW_POSITION_START = 10_000


@router.get("/canonical-fields", response_model=list[CanonicalFieldOut])
def list_canonical_fields(session: Session = Depends(get_session)) -> list[CanonicalField]:
    return list(session.scalars(select(CanonicalField).order_by(CanonicalField.position, CanonicalField.key)))


@router.post("/canonical-fields", response_model=CanonicalFieldOut, status_code=201)
def create_canonical_field(body: CanonicalFieldCreate, session: Session = Depends(get_session)) -> CanonicalField:
    """Approve a proposed canonical field, and link the template field that proposed it."""
    if session.get(CanonicalField, body.key) is not None:
        raise HTTPException(409, f"The canonical field {body.key} already exists. Link to it instead.")

    source_field = None
    if body.template_field_id is not None:
        source_field = session.get(TemplateField, body.template_field_id)
        if source_field is None:
            raise HTTPException(404, "Template field not found")

    position = max(session.scalar(select(func.max(CanonicalField.position))) or 0, _REVIEW_POSITION_START - 1) + 1
    created = CanonicalField(
        key=body.key,
        label=body.label.strip(),
        description=body.description.strip(),
        value_type=body.value_type,
        category=body.category,
        position=position,
        source="review",
    )
    session.add(created)
    session.flush()

    if source_field is not None:
        proposing = session.scalars(
            select(TemplateField).where(
                TemplateField.template_id == source_field.template_id,
                TemplateField.canonical_key.is_(None),
                TemplateField.proposed_canonical_field["key"].astext == body.key,
            )
        )
        for f in {source_field, *proposing}:
            f.canonical_key = body.key
            f.proposed_canonical_field = None
    session.commit()
    return created
