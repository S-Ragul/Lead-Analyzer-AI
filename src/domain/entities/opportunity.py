from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime
from enum import Enum


class OpportunityStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass(frozen=True)
class Opportunity:
    opportunity_id: str
    prospect_id: str
    lead_id: str
    region_scope: list[str]
    status: OpportunityStatus
    created_at: datetime
    updated_at: datetime
