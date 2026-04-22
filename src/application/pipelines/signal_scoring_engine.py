from __future__ import annotations
import dataclasses

from src.application.orchestrators.agent_state import AgentState
from src.domain.value_objects.signal_score import SignalScore
from src.domain.value_objects.buying_signal import BuyingSignal
from src.domain.value_objects.decision_hierarchy import DecisionHierarchy
from src.domain.value_objects.recent_activity import RecentActivity
from src.domain.entities.jd_analysis import JDAnalysis


class SignalScoringEngine:
    """
    Computes a SignalScore from the populated AgentState after all Stage 1 agents
    have run. Reconstructs domain VOs from the dict representations stored in state,
    then delegates to SignalScore.compute() for the actual scoring logic.

    This class has no external dependencies — it is a pure computation over state.
    """

    def compute(self, state: AgentState) -> SignalScore:
        buying_signals = None
        if state.get("buying_signals"):
            try:
                buying_signals = BuyingSignal(**state["buying_signals"])
            except Exception:
                pass

        decision_hierarchy = None
        if state.get("decision_hierarchy"):
            try:
                decision_hierarchy = DecisionHierarchy(**state["decision_hierarchy"])
            except Exception:
                pass

        recent_activity = None
        if state.get("recent_activity"):
            try:
                recent_activity = RecentActivity(**state["recent_activity"])
            except Exception:
                pass

        jd_analysis = None
        if state.get("jd_analysis"):
            try:
                jd_analysis = JDAnalysis(**state["jd_analysis"])
            except Exception:
                pass

        return SignalScore.compute(
            buying_signals=buying_signals,
            jd_analysis=jd_analysis,
            decision_hierarchy=decision_hierarchy,
            recent_activity=recent_activity,
        )
