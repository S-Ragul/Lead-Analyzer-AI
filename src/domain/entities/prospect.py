from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime
from enum import Enum


class ProspectStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass(frozen=True)
class Prospect:
    prospect_id: str
    lead_id: str
    contact_name: str | None
    contact_phone: str | None
    contact_linkedin: str | None
    job_description: str | None
    status: ProspectStatus
    created_at: datetime
    updated_at: datetime
