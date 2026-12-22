"""Templates and template fields; canonical_fields.source.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-21
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _jsonb(name: str, default: str) -> sa.Column:
    return sa.Column(name, postgresql.JSONB(), nullable=False, server_default=sa.text(f"'{default}'::jsonb"))


def upgrade() -> None:
    op.add_column(
        "canonical_fields", sa.Column("source", sa.String(16), nullable=False, server_default="seed")
    )

    op.create_table(
        "templates",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("payer", sa.String(200), nullable=False),
        sa.Column("name", sa.String(300), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("filename", sa.String(300), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False, unique=True),
        sa.Column("pdf_kind", sa.String(16), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("storage_key", sa.String(300), nullable=False),
        sa.Column("page_count", sa.Integer(), nullable=False, server_default="0"),
        _jsonb("pages", "[]"),
        sa.Column("error", sa.Text(), nullable=True),
        _jsonb("ingest_meta", "{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("payer", "name", "version"),
    )
    op.create_index("ix_templates_status", "templates", ["status"])

    op.create_table(
        "template_fields",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "template_id", sa.Integer(), sa.ForeignKey("templates.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("pdf_field_name", sa.Text(), nullable=False),
        sa.Column("field_type", sa.String(16), nullable=False),
        sa.Column("page", sa.Integer(), nullable=False),
        sa.Column("rect", postgresql.JSONB(), nullable=False),
        _jsonb("widgets", "[]"),
        _jsonb("options", "[]"),
        _jsonb("export_values", "[]"),
        sa.Column("max_len", sa.Integer(), nullable=True),
        _jsonb("flags", "[]"),
        sa.Column("format_action", sa.Text(), nullable=True),
        sa.Column("tooltip", sa.Text(), nullable=True),
        sa.Column("nearby_text", sa.Text(), nullable=True),
        sa.Column("label", sa.Text(), nullable=False, server_default=""),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("section", sa.Text(), nullable=False, server_default=""),
        sa.Column(
            "canonical_key",
            sa.String(128),
            sa.ForeignKey("canonical_fields.key", ondelete="SET NULL", onupdate="CASCADE"),
            nullable=True,
        ),
        sa.Column("proposed_canonical_field", postgresql.JSONB(), nullable=True),
        _jsonb("option_labels", "{}"),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("reviewed", sa.Boolean(), nullable=False, server_default="false"),
        sa.UniqueConstraint("template_id", "pdf_field_name"),
    )
    op.create_index("ix_template_fields_template_id", "template_fields", ["template_id"])
    op.create_index("ix_template_fields_canonical_key", "template_fields", ["canonical_key"])


def downgrade() -> None:
    op.drop_table("template_fields")
    op.drop_table("templates")
    op.drop_column("canonical_fields", "source")
