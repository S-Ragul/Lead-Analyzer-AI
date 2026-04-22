from __future__ import annotations
import uuid
from datetime import datetime

from sqlalchemy import ARRAY, DateTime, String, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from src.infrastructure.db.postgres.connection import Base


class OpportunityModel(Base):
    __tablename__ = "opportunities"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    opportunity_id: Mapped[str] = mapped_column(String, unique=True, index=True, nullable=False)
    prospect_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    lead_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    region_scope: Mapped[list[str] | None] = mapped_column(ARRAY(String), nullable=True)
    report: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    similar_leads: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    rag_queries_used: Mapped[list[str] | None] = mapped_column(ARRAY(String), nullable=True)
    market_insights: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    status: Mapped[str] = mapped_column(String, nullable=False, default="pending")
    analyzed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
