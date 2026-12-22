"""Database models: clinics, their data schemas and patients (M0), the canonical schema, and templates (M1)."""

from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class Clinic(Base):
    __tablename__ = "clinics"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    schemas: Mapped[list["ClinicSchema"]] = relationship(
        back_populates="clinic", cascade="all, delete-orphan", passive_deletes=True
    )


class ClinicSchema(Base):
    """A versioned JSON Schema describing one clinic's patient records."""

    __tablename__ = "clinic_schemas"
    __table_args__ = (UniqueConstraint("clinic_id", "version"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    clinic_id: Mapped[int] = mapped_column(ForeignKey("clinics.id", ondelete="CASCADE"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    json_schema: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    clinic: Mapped[Clinic] = relationship(back_populates="schemas")
    links: Mapped[list["ClinicFieldLink"]] = relationship(
        back_populates="clinic_schema", cascade="all, delete-orphan", passive_deletes=True
    )


class Patient(Base):
    """A patient record stored in its clinic's own shape (see ClinicSchema)."""

    __tablename__ = "patients"

    id: Mapped[int] = mapped_column(primary_key=True)
    clinic_id: Mapped[int] = mapped_column(ForeignKey("clinics.id", ondelete="CASCADE"), index=True)
    clinic_schema_id: Mapped[int] = mapped_column(
        ForeignKey("clinic_schemas.id", ondelete="CASCADE"), index=True
    )
    data: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CanonicalField(Base):
    """One field of the shared canonical schema that forms and clinics both link to."""

    __tablename__ = "canonical_fields"

    key: Mapped[str] = mapped_column(String(128), primary_key=True)
    label: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    value_type: Mapped[str] = mapped_column(String(32))
    category: Mapped[str] = mapped_column(String(32))
    position: Mapped[int] = mapped_column(Integer, default=0)  # display order within the schema
    # "seed" (app/seed/canonical.py) or "review" (a reviewer approved an LLM proposal).
    source: Mapped[str] = mapped_column(String(16), default="seed", server_default="seed")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ClinicFieldLink(Base):
    """Links a canonical field to where its value lives in one clinic schema's records."""

    __tablename__ = "clinic_field_links"
    __table_args__ = (UniqueConstraint("clinic_schema_id", "canonical_key"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    clinic_schema_id: Mapped[int] = mapped_column(
        ForeignKey("clinic_schemas.id", ondelete="CASCADE"), index=True
    )
    canonical_key: Mapped[str] = mapped_column(
        ForeignKey("canonical_fields.key", ondelete="CASCADE"), index=True
    )
    # Dotted path with list indexes, e.g. "coverages[0].memberId". See app.mapping.resolve_path.
    source_path: Mapped[str] = mapped_column(String(256))

    clinic_schema: Mapped[ClinicSchema] = relationship(back_populates="links")


class TemplateStatus:
    PROCESSING = "processing"  # saved, ingestion running
    NEEDS_REVIEW = "needs_review"
    READY = "ready"
    FAILED = "failed"  # ingestion errored; the PDF is kept so it can be retried


class Template(Base):
    """A blank payer form in the global template library."""

    __tablename__ = "templates"
    __table_args__ = (UniqueConstraint("payer", "name", "version"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    payer: Mapped[str] = mapped_column(String(200))
    name: Mapped[str] = mapped_column(String(300))
    version: Mapped[int] = mapped_column(Integer)  # 1, 2, ... per payer + name, as payers revise forms
    filename: Mapped[str] = mapped_column(String(300))
    sha256: Mapped[str] = mapped_column(String(64), unique=True)
    pdf_kind: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16), index=True)
    storage_key: Mapped[str] = mapped_column(String(300))
    page_count: Mapped[int] = mapped_column(Integer, default=0)
    # Per page: {"width", "height"} in points as displayed (crop box, rotation applied), plus the "crop_box"
    # and "rotation" needed to turn PDF coordinates into display coordinates.
    pages: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    error: Mapped[str | None] = mapped_column(Text)
    # Labeling run details: model, prompt version, token usage, duration.
    ingest_meta: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    fields: Mapped[list["TemplateField"]] = relationship(
        back_populates="template",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="TemplateField.position",
    )


class TemplateField(Base):
    """One fillable field of a template: its structure read from the PDF, and its meaning from labeling and review.

    A field can have several widgets (radio buttons, or the same field repeated on several pages). `page` and
    `rect` describe the first widget; `widgets` lists them all. Rects are PDF coordinates [x0, y0, x1, y1].
    """

    __tablename__ = "template_fields"
    __table_args__ = (UniqueConstraint("template_id", "pdf_field_name"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    template_id: Mapped[int] = mapped_column(ForeignKey("templates.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer)  # reading order; shown to reviewers (and the LLM) as position + 1

    # Structure, from the PDF (app/ingest/extract.py)
    pdf_field_name: Mapped[str] = mapped_column(Text)
    field_type: Mapped[str] = mapped_column(String(16))  # text | checkbox | radio | dropdown | listbox | signature
    page: Mapped[int] = mapped_column(Integer)  # 0-based
    rect: Mapped[list[float]] = mapped_column(JSONB)
    widgets: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)  # {page, rect, export_value}
    options: Mapped[list[dict[str, str]]] = mapped_column(JSONB, default=list)  # dropdown/listbox {value, label}
    export_values: Mapped[list[str]] = mapped_column(JSONB, default=list)  # checkbox/radio "on" state names
    max_len: Mapped[int | None] = mapped_column(Integer)
    flags: Mapped[list[str]] = mapped_column(JSONB, default=list)  # e.g. required, multiline, comb
    format_action: Mapped[str | None] = mapped_column(Text)  # JavaScript format action, e.g. AFDate_FormatEx
    tooltip: Mapped[str | None] = mapped_column(Text)
    nearby_text: Mapped[str | None] = mapped_column(Text)

    # Meaning, from labeling, corrected in review
    label: Mapped[str] = mapped_column(Text, default="")
    description: Mapped[str] = mapped_column(Text, default="")
    section: Mapped[str] = mapped_column(Text, default="")
    canonical_key: Mapped[str | None] = mapped_column(
        ForeignKey("canonical_fields.key", ondelete="SET NULL", onupdate="CASCADE"), index=True
    )
    # {key, label, description, value_type, category} when no canonical field fits. Cleared when approved or rejected.
    proposed_canonical_field: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    option_labels: Mapped[dict[str, str]] = mapped_column(JSONB, default=dict)  # export value -> what it means
    confidence: Mapped[float | None] = mapped_column(Float)
    reviewed: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")

    template: Mapped[Template] = relationship(back_populates="fields")
