"""Clinics, clinic schemas, patients, canonical fields and clinic field links.

Revision ID: 0001
Revises:
Create Date: 2026-12-21
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _created_at() -> sa.Column:
    return sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def upgrade() -> None:
    op.create_table(
        "clinics",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("slug", sa.String(64), nullable=False, unique=True),
        sa.Column("name", sa.String(200), nullable=False),
        _created_at(),
    )
    op.create_table(
        "clinic_schemas",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("clinic_id", sa.Integer(), sa.ForeignKey("clinics.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("json_schema", postgresql.JSONB(), nullable=False),
        _created_at(),
        sa.UniqueConstraint("clinic_id", "version"),
    )
    op.create_index("ix_clinic_schemas_clinic_id", "clinic_schemas", ["clinic_id"])

    op.create_table(
        "patients",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("clinic_id", sa.Integer(), sa.ForeignKey("clinics.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "clinic_schema_id",
            sa.Integer(),
            sa.ForeignKey("clinic_schemas.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("data", postgresql.JSONB(), nullable=False),
        _created_at(),
    )
    op.create_index("ix_patients_clinic_id", "patients", ["clinic_id"])
    op.create_index("ix_patients_clinic_schema_id", "patients", ["clinic_schema_id"])

    op.create_table(
        "canonical_fields",
        sa.Column("key", sa.String(128), primary_key=True),
        sa.Column("label", sa.String(200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("value_type", sa.String(32), nullable=False),
        sa.Column("category", sa.String(32), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
        _created_at(),
    )

    op.create_table(
        "clinic_field_links",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "clinic_schema_id",
            sa.Integer(),
            sa.ForeignKey("clinic_schemas.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "canonical_key",
            sa.String(128),
            sa.ForeignKey("canonical_fields.key", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("source_path", sa.String(256), nullable=False),
        sa.UniqueConstraint("clinic_schema_id", "canonical_key"),
    )
    op.create_index("ix_clinic_field_links_clinic_schema_id", "clinic_field_links", ["clinic_schema_id"])
    op.create_index("ix_clinic_field_links_canonical_key", "clinic_field_links", ["canonical_key"])


def downgrade() -> None:
    op.drop_table("clinic_field_links")
    op.drop_table("canonical_fields")
    op.drop_table("patients")
    op.drop_table("clinic_schemas")
    op.drop_table("clinics")
