"""Create initial database schema: leads, prospects, opportunities tables.

Revision ID: 001
Revises:
Create Date: 2026-03-14
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── leads ─────────────────────────────────────────────────────────────────
    op.create_table(
        "leads",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("lead_id", sa.String(), nullable=False),
        sa.Column("domain", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False, server_default="pending"),
        sa.Column("raw_inputs", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("report", postgresql.JSONB(), nullable=True),
        sa.Column("sources_used", postgresql.ARRAY(sa.String()), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("analyzed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cache_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_leads_lead_id", "leads", ["lead_id"], unique=True)
    op.create_index("ix_leads_domain", "leads", ["domain"], unique=False)

    # ── prospects ─────────────────────────────────────────────────────────────
    op.create_table(
        "prospects",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("prospect_id", sa.String(), nullable=False),
        sa.Column("lead_id", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False, server_default="pending"),
        sa.Column("raw_inputs", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("report", postgresql.JSONB(), nullable=True),
        sa.Column("jd_analysis", postgresql.JSONB(), nullable=True),
        sa.Column("enriched_categories", postgresql.ARRAY(sa.String()), nullable=True),
        sa.Column("gaps_filled", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("cross_validated", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("analyzed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_prospects_prospect_id", "prospects", ["prospect_id"], unique=True)
    op.create_index("ix_prospects_lead_id", "prospects", ["lead_id"], unique=False)

    # ── opportunities ─────────────────────────────────────────────────────────
    op.create_table(
        "opportunities",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("opportunity_id", sa.String(), nullable=False),
        sa.Column("prospect_id", sa.String(), nullable=False),
        sa.Column("lead_id", sa.String(), nullable=False),
        sa.Column("region_scope", postgresql.ARRAY(sa.String()), nullable=True),
        sa.Column("report", postgresql.JSONB(), nullable=True),
        sa.Column("similar_leads", postgresql.JSONB(), nullable=True),
        sa.Column("rag_queries_used", postgresql.ARRAY(sa.String()), nullable=True),
        sa.Column("market_insights", postgresql.JSONB(), nullable=True),
        sa.Column("status", sa.String(), nullable=False, server_default="pending"),
        sa.Column("analyzed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index(
        "ix_opportunities_opportunity_id", "opportunities", ["opportunity_id"], unique=True
    )
    op.create_index(
        "ix_opportunities_prospect_id", "opportunities", ["prospect_id"], unique=False
    )
    op.create_index(
        "ix_opportunities_lead_id", "opportunities", ["lead_id"], unique=False
    )


def downgrade() -> None:
    op.drop_table("opportunities")
    op.drop_table("prospects")
    op.drop_table("leads")
