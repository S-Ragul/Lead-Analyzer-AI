from __future__ import annotations

import dataclasses
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.entities.intelligence_report import IntelligenceReport, ReportMetadata
from src.domain.entities.jd_analysis import JDAnalysis
from src.domain.entities.lead import Lead, LeadStatus
from src.domain.interfaces.repositories.lead_repository import ILeadRepository
from src.domain.value_objects.buying_signal import BuyingSignal
from src.domain.value_objects.company_info import CompanyInfo
from src.domain.value_objects.competitive_context import CompetitiveContext
from src.domain.value_objects.decision_hierarchy import DecisionHierarchy
from src.domain.value_objects.engagement_history import EngagementHistory
from src.domain.value_objects.personal_interests import PersonalInterests
from src.domain.value_objects.prospect_profile import ProspectProfileVO
from src.domain.value_objects.recent_activity import RecentActivity
from src.domain.value_objects.signal_score import SignalScore
from src.infrastructure.db.postgres.models.lead_model import LeadModel

# Default TTL used when CACHE_TTL_DAYS is not retrievable at call site
_DEFAULT_CACHE_TTL_DAYS = 7


class PostgresLeadRepository(ILeadRepository):
    """PostgreSQL implementation of ILeadRepository using async SQLAlchemy."""

    def __init__(self, session: AsyncSession, cache_ttl_days: int = _DEFAULT_CACHE_TTL_DAYS) -> None:
        self._session = session
        self._cache_ttl_days = cache_ttl_days

    # ------------------------------------------------------------------
    # Public interface methods
    # ------------------------------------------------------------------

    async def save(self, lead: Lead, report: IntelligenceReport) -> None:
        """Upsert a LeadModel with the serialized IntelligenceReport JSONB."""
        import json
        raw = dataclasses.asdict(report)
        report_dict = json.loads(json.dumps(raw, default=str))
        analyzed_at = report.metadata.analyzed_at
        cache_expires_at = analyzed_at + timedelta(days=self._cache_ttl_days)

        raw_inputs = {
            "company_url": lead.company_url,
            "contact_email": lead.contact_email,
            "linkedin_url": lead.linkedin_url,
            "company_name": lead.company_name,
            "prospect_name": lead.prospect_name,
            "job_title": lead.job_title,
        }

        stmt = (
            insert(LeadModel)
            .values(
                id=uuid.uuid4(),
                lead_id=lead.lead_id,
                domain=lead.domain,
                status=lead.status.value,
                raw_inputs=raw_inputs,
                report=report_dict,
                sources_used=report.metadata.sources_used,
                confidence=report.metadata.confidence,
                analyzed_at=analyzed_at,
                cache_expires_at=cache_expires_at,
            )
            .on_conflict_do_update(
                index_elements=["lead_id"],
                set_={
                    "status": lead.status.value,
                    "report": report_dict,
                    "sources_used": report.metadata.sources_used,
                    "confidence": report.metadata.confidence,
                    "analyzed_at": analyzed_at,
                    "cache_expires_at": cache_expires_at,
                    "updated_at": datetime.now(tz=timezone.utc),
                },
            )
        )
        await self._session.execute(stmt)

    async def get_by_lead_id(self, lead_id: str) -> IntelligenceReport | None:
        """Retrieve IntelligenceReport by lead_id regardless of cache expiry."""
        stmt = select(LeadModel).where(LeadModel.lead_id == lead_id)
        result = await self._session.execute(stmt)
        row = result.scalar_one_or_none()
        if row is None:
            return None
        return self._to_domain(row)

    async def get_by_domain(self, domain: str) -> IntelligenceReport | None:
        """Retrieve a non-expired IntelligenceReport by domain."""
        now = datetime.now(tz=timezone.utc)
        stmt = (
            select(LeadModel)
            .where(LeadModel.domain == domain)
            .where(LeadModel.cache_expires_at > now)
            .order_by(LeadModel.analyzed_at.desc())
            .limit(1)
        )
        result = await self._session.execute(stmt)
        row = result.scalar_one_or_none()
        if row is None:
            return None
        return self._to_domain(row)

    async def get_by_domain_and_email(
        self, domain: str, email: str | None, prospect_name: str | None = None,
    ) -> IntelligenceReport | None:
        """Retrieve a non-expired report by domain + person identifier.

        Filters by contact_email (inside raw_inputs JSONB) when provided.
        Falls back to prospect_name (inside raw_inputs JSONB) when email is
        absent but prospect_name is given.  Returns None if neither person
        identifier is supplied — callers must not get an arbitrary record for
        the domain.
        """
        if not email and not prospect_name:
            return None

        now = datetime.now(tz=timezone.utc)
        stmt = select(LeadModel).where(
            LeadModel.domain == domain,
            LeadModel.cache_expires_at > now,
        )
        if email:
            stmt = stmt.where(LeadModel.raw_inputs["contact_email"].astext == email)
        elif prospect_name:
            stmt = stmt.where(LeadModel.raw_inputs["prospect_name"].astext == prospect_name)
        stmt = stmt.order_by(LeadModel.analyzed_at.desc()).limit(1)
        result = await self._session.execute(stmt)
        row = result.scalar_one_or_none()
        if row is None:
            return None
        return self._to_domain(row)

    async def update_status(self, lead_id: str, status: LeadStatus) -> None:
        """Update the status field and bump updated_at."""
        stmt = (
            update(LeadModel)
            .where(LeadModel.lead_id == lead_id)
            .values(status=status.value, updated_at=datetime.now(tz=timezone.utc))
        )
        await self._session.execute(stmt)

    async def list_leads(self, limit: int = 50, offset: int = 0) -> list[dict]:
        """Return summary rows for all leads, newest first."""
        stmt = (
            select(LeadModel)
            .order_by(LeadModel.analyzed_at.desc())
            .limit(limit)
            .offset(offset)
        )
        result = await self._session.execute(stmt)
        rows = result.scalars().all()
        return [
            {
                "lead_id": r.lead_id,
                "domain": r.domain,
                "status": r.status,
                "company_name": ((r.report or {}).get("company_info") or {}).get("name") if r.report else None,
                "industry": ((r.report or {}).get("company_info") or {}).get("industry") if r.report else None,
                "opportunity_score": ((r.report or {}).get("opportunity_score") or {}).get("normalized_score") if r.report else None,
                "sources_used": r.sources_used or [],
                "analyzed_at": r.analyzed_at.isoformat() if r.analyzed_at else None,
            }
            for r in rows
        ]

    async def count_leads(self) -> int:
        """Return total count of leads."""
        result = await self._session.execute(select(func.count()).select_from(LeadModel))
        return result.scalar_one()

    # ------------------------------------------------------------------
    # Private reconstruction helpers
    # ------------------------------------------------------------------

    def _to_domain(self, row: LeadModel) -> IntelligenceReport:
        """
        Reconstruct a full IntelligenceReport from a LeadModel row.

        Every category uses careful None-checking: if the stored JSONB is
        missing or None for a category, the corresponding VO is set to None.
        This method MUST NOT raise on any missing key — it always returns a
        complete IntelligenceReport with optional fields defaulting to None.
        """
        report_data: dict[str, Any] = row.report or {}

        company_info = self._build_company_info(report_data.get("company_info"))
        prospect_profile = self._build_prospect_profile(report_data.get("prospect_profile"))
        recent_activity = self._build_recent_activity(report_data.get("recent_activity"))
        buying_signals = self._build_buying_signal(report_data.get("buying_signals"))
        decision_hierarchy = self._build_decision_hierarchy(report_data.get("decision_hierarchy"))
        competitive_context = self._build_competitive_context(report_data.get("competitive_context"))
        engagement_history = self._build_engagement_history(report_data.get("engagement_history"))
        personal_interests = self._build_personal_interests(report_data.get("personal_interests"))
        opportunity_score = self._build_signal_score(report_data.get("opportunity_score"))
        jd_analysis = self._build_jd_analysis(report_data.get("jd_analysis"))
        metadata = self._build_metadata(report_data.get("metadata"), row)

        return IntelligenceReport(
            report_id=report_data.get("report_id", str(row.id)),
            lead_id=report_data.get("lead_id", row.lead_id),
            prospect_id=report_data.get("prospect_id"),
            opportunity_id=report_data.get("opportunity_id"),
            company_info=company_info,
            prospect_profile=prospect_profile,
            recent_activity=recent_activity,
            buying_signals=buying_signals,
            decision_hierarchy=decision_hierarchy,
            competitive_context=competitive_context,
            engagement_history=engagement_history,
            personal_interests=personal_interests,
            opportunity_score=opportunity_score,
            jd_analysis=jd_analysis,
            metadata=metadata,
        )

    # ------------------------------------------------------------------
    # Category builders — each returns VO or None on any problem
    # ------------------------------------------------------------------

    @staticmethod
    def _build_company_info(d: dict | None) -> CompanyInfo | None:
        if not d:
            return None
        try:
            return CompanyInfo(
                name=d.get("name"),
                domain=d.get("domain"),
                industry=d.get("industry"),
                employee_count_range=d.get("employee_count_range"),
                estimated_revenue=d.get("estimated_revenue"),
                funding_stage=d.get("funding_stage"),
                total_funding=d.get("total_funding"),
                headquarters=d.get("headquarters"),
                founded_year=d.get("founded_year"),
                products_services=d.get("products_services") or [],
                tech_stack=d.get("tech_stack") or [],
                confidence=float(d.get("confidence", 0.0)),
            )
        except Exception:
            return None

    @staticmethod
    def _build_prospect_profile(d: dict | None) -> ProspectProfileVO | None:
        if not d:
            return None
        try:
            return ProspectProfileVO(
                full_name=d.get("full_name"),
                current_title=d.get("current_title"),
                seniority_level=d.get("seniority_level"),
                department=d.get("department"),
                years_at_company=d.get("years_at_company"),
                career_summary=d.get("career_summary"),
                linkedin_url=d.get("linkedin_url"),
                education=d.get("education") or [],
                confidence=float(d.get("confidence", 0.0)),
            )
        except Exception:
            return None

    @staticmethod
    def _build_recent_activity(d: dict | None) -> RecentActivity | None:
        if not d:
            return None
        try:
            return RecentActivity(
                recent_hires=d.get("recent_hires") or [],
                product_launches=d.get("product_launches") or [],
                expansions=d.get("expansions") or [],
                press_mentions=d.get("press_mentions") or [],
                job_openings_count=d.get("job_openings_count"),
                last_funding_date=d.get("last_funding_date"),
                confidence=float(d.get("confidence", 0.0)),
            )
        except Exception:
            return None

    @staticmethod
    def _build_buying_signal(d: dict | None) -> BuyingSignal | None:
        if not d:
            return None
        try:
            return BuyingSignal(
                has_recent_funding=bool(d.get("has_recent_funding", False)),
                funding_amount=d.get("funding_amount"),
                has_hiring_spree=bool(d.get("has_hiring_spree", False)),
                open_roles_count=d.get("open_roles_count"),
                has_crm_job_opening=bool(d.get("has_crm_job_opening", False)),
                has_expansion=bool(d.get("has_expansion", False)),
                pain_points=d.get("pain_points") or [],
                urgency_level=d.get("urgency_level", "Low"),
                confidence=float(d.get("confidence", 0.0)),
            )
        except Exception:
            return None

    @staticmethod
    def _build_decision_hierarchy(d: dict | None) -> DecisionHierarchy | None:
        if not d:
            return None
        try:
            return DecisionHierarchy(
                ceo=d.get("ceo"),
                cto=d.get("cto"),
                cfo=d.get("cfo"),
                vp_engineering=d.get("vp_engineering"),
                budget_owners=d.get("budget_owners") or [],
                decision_process=d.get("decision_process"),
                committee_buying=bool(d.get("committee_buying", False)),
                c_suite_change_recent=bool(d.get("c_suite_change_recent", False)),
                confidence=float(d.get("confidence", 0.0)),
            )
        except Exception:
            return None

    @staticmethod
    def _build_competitive_context(d: dict | None) -> CompetitiveContext | None:
        if not d:
            return None
        try:
            return CompetitiveContext(
                main_competitors=d.get("main_competitors") or [],
                market_position=d.get("market_position"),
                industry_trends=d.get("industry_trends") or [],
                differentiation=d.get("differentiation") or [],
                market_size_estimate=d.get("market_size_estimate"),
                confidence=float(d.get("confidence", 0.0)),
            )
        except Exception:
            return None

    @staticmethod
    def _build_engagement_history(d: dict | None) -> EngagementHistory | None:
        if not d:
            return None
        try:
            return EngagementHistory(
                past_interactions=d.get("past_interactions") or [],
                last_contact_date=d.get("last_contact_date"),
                interaction_count=int(d.get("interaction_count", 0)),
                overall_sentiment=d.get("overall_sentiment", "neutral"),
                key_themes=d.get("key_themes") or [],
                retrieved_doc_count=int(d.get("retrieved_doc_count", 0)),
                confidence=float(d.get("confidence", 0.0)),
            )
        except Exception:
            return None

    @staticmethod
    def _build_personal_interests(d: dict | None) -> PersonalInterests | None:
        if not d:
            return None
        try:
            return PersonalInterests(
                speaking_topics=d.get("speaking_topics") or [],
                publications=d.get("publications") or [],
                community_involvement=d.get("community_involvement") or [],
                social_causes=d.get("social_causes") or [],
                hobbies_inferred=d.get("hobbies_inferred") or [],
                confidence=float(d.get("confidence", 0.0)),
            )
        except Exception:
            return None

    @staticmethod
    def _build_signal_score(d: dict | None) -> SignalScore | None:
        if not d:
            return None
        try:
            return SignalScore(
                raw_score=int(d.get("raw_score", 0)),
                normalized_score=int(d.get("normalized_score", 0)),
                breakdown=d.get("breakdown") or {},
            )
        except Exception:
            return None

    @staticmethod
    def _build_jd_analysis(d: dict | None) -> JDAnalysis | None:
        if not d:
            return None
        try:
            return JDAnalysis(
                required_skills=d.get("required_skills") or [],
                seniority=d.get("seniority", ""),
                domain_area=d.get("domain_area", ""),
                tech_stack=d.get("tech_stack") or [],
                urgency_signals=d.get("urgency_signals") or [],
                has_urgency=bool(d.get("has_urgency", False)),
                raw_text=d.get("raw_text", ""),
            )
        except Exception:
            return None

    @staticmethod
    def _build_metadata(d: dict | None, row: LeadModel) -> ReportMetadata:
        """Build ReportMetadata, falling back to row-level data when JSONB metadata is absent."""
        if d:
            try:
                analyzed_at_raw = d.get("analyzed_at")
                if isinstance(analyzed_at_raw, str):
                    analyzed_at = datetime.fromisoformat(analyzed_at_raw)
                elif isinstance(analyzed_at_raw, datetime):
                    analyzed_at = analyzed_at_raw
                else:
                    analyzed_at = row.analyzed_at or row.created_at

                return ReportMetadata(
                    sources_used=d.get("sources_used") or [],
                    confidence=float(d.get("confidence", 0.0)),
                    resolved_domain=d.get("resolved_domain", row.domain),
                    cached=bool(d.get("cached", False)),
                    analyzed_at=analyzed_at,
                )
            except Exception:
                pass

        # Fallback: reconstruct from row fields
        return ReportMetadata(
            sources_used=row.sources_used or [],
            confidence=float(row.confidence or 0.0),
            resolved_domain=row.domain,
            cached=False,
            analyzed_at=row.analyzed_at or row.created_at,
        )
