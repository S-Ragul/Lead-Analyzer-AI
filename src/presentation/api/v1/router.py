from __future__ import annotations

from fastapi import APIRouter

from src.presentation.api.v1.lead import router as lead_router
from src.presentation.api.v1.prospect import router as prospect_router
from src.presentation.api.v1.opportunity import router as opportunity_router

router = APIRouter()
router.include_router(lead_router, prefix="/lead", tags=["Lead Intelligence"])
router.include_router(prospect_router, prefix="/prospect", tags=["Prospect Intelligence"])
router.include_router(opportunity_router, prefix="/opportunity", tags=["Opportunity Intelligence"])
