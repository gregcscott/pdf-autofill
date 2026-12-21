"""Database models for M0: clinics, their data schemas, patients, and the canonical schema.

Template tables arrive in M1.
"""

from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func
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
