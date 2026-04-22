from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime
from enum import Enum


class LeadStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass(frozen=True)
class Lead:
    lead_id: str
    domain: str
    company_url: str | None
    contact_email: str | None
    linkedin_url: str | None
    company_name: str | None
    prospect_name: str | None
    job_title: str | None
    status: LeadStatus
    created_at: datetime
    updated_at: datetime
