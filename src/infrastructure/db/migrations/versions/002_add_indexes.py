"""Add composite indexes for common query patterns.

Revision ID: 002_add_indexes
Revises: 001
Create Date: 2026-03-14
"""

from __future__ import annotations

from alembic import op

revision = "002_add_indexes"
down_revision = "001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # leads: composite index for Stage 1 domain cache check
    # query pattern: WHERE domain = ? AND cache_expires_at > now()
    op.create_index(
        "ix_leads_domain_cache_expires_at",
        "leads",
        ["domain", "cache_expires_at"],
        unique=False,
    )

    # prospects: composite index for lead → prospect lookups
    # query pattern: WHERE lead_id = ? ORDER BY created_at DESC
    op.create_index(
        "ix_prospects_lead_id_created_at",
        "prospects",
        ["lead_id", "created_at"],
        unique=False,
    )

    # opportunities: composite index for prospect → opportunity lookups
    # query pattern: WHERE prospect_id = ? ORDER BY created_at DESC
    op.create_index(
        "ix_opportunities_prospect_id_created_at",
        "opportunities",
        ["prospect_id", "created_at"],
        unique=False,
    )

    # leads: partial index for status-filtered polling queries
    # query pattern: WHERE status = 'processing' (Celery worker pickup)
    op.create_index(
        "ix_leads_status_processing",
        "leads",
        ["status"],
        unique=False,
        postgresql_where="status = 'processing'",
    )


def downgrade() -> None:
    op.drop_index("ix_leads_status_processing", table_name="leads")
    op.drop_index("ix_opportunities_prospect_id_created_at", table_name="opportunities")
    op.drop_index("ix_prospects_lead_id_created_at", table_name="prospects")
    op.drop_index("ix_leads_domain_cache_expires_at", table_name="leads")
