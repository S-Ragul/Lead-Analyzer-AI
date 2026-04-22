from __future__ import annotations
import uuid
from datetime import datetime

from sqlalchemy import ARRAY, Boolean, DateTime, Float, Integer, String, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from src.infrastructure.db.postgres.connection import Base


class ProspectModel(Base):
    __tablename__ = "prospects"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    prospect_id: Mapped[str] = mapped_column(String, unique=True, index=True, nullable=False)
    lead_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False, default="pending")
    raw_inputs: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    report: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    jd_analysis: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    enriched_categories: Mapped[list[str] | None] = mapped_column(ARRAY(String), nullable=True)
    gaps_filled: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cross_validated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    analyzed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
