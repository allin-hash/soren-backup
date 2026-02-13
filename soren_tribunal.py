#!/usr/bin/env python3
"""
soren_tribunal.py — CSS Tribunal for multi-specialist conflict adjudication.

Protocol:
  1) Hard veto checks (safety/sovereignty)
  2) Pareto frontier filter
  3) Weighted utility scoring
  4) Tie-break by reversibility, then safety
  5) Escalate if confidence/risk gates require Governor decision
"""

from dataclasses import dataclass, field
from typing import Dict, List, Tuple


@dataclass(frozen=True)
class SpecialistProposal:
    specialist_id: str
    action_plan: str
    assumptions: List[str]
    evidence: List[str]
    confidence: float  # 0.0 - 1.0
    risk: float  # 0.0 - 1.0
    reversibility: float  # 0.0 - 1.0
    time_cost: float  # relative units, >= 0
    strategic_fit: float = 0.5  # 0.0 - 1.0
    consequential: bool = False
    tags: List[str] = field(default_factory=list)


@dataclass(frozen=True)
class TribunalCase:
    case_id: str
    goal: str
    proposals: List[SpecialistProposal]


@dataclass(frozen=True)
class TribunalRuling:
    case_id: str
    selected_specialist_id: str
    selected_plan: str
    confidence_band: str
    requires_governor_approval: bool
    rollback_plan: str
    validation_plan: str
    rejected_reasons: Dict[str, str]
    axis_scores: Dict[str, float]


class CSSTribunal:
    """Adjudicates competing specialist proposals."""

    def __init__(self, config):
        self.veto_risk_threshold = getattr(config, "tribunal_veto_risk_threshold", 0.85)
        self.escalation_risk_threshold = getattr(config, "tribunal_escalation_risk_threshold", 0.60)
        self.escalation_confidence_threshold = getattr(config, "tribunal_escalation_confidence_threshold", 0.45)
        self.weights = {
            "safety": getattr(config, "tribunal_weight_safety", 0.24),
            "sovereignty": getattr(config, "tribunal_weight_sovereignty", 0.22),
            "correctness": getattr(config, "tribunal_weight_correctness", 0.20),
            "reversibility": getattr(config, "tribunal_weight_reversibility", 0.16),
            "resource_efficiency": getattr(config, "tribunal_weight_resource_efficiency", 0.08),
            "strategic_fit": getattr(config, "tribunal_weight_strategic_fit", 0.10),
        }

    def adjudicate(self, case: TribunalCase) -> TribunalRuling:
        if not case.proposals:
            raise ValueError("Tribunal case has no proposals")

        vetoed: Dict[str, str] = {}
        eligible: List[SpecialistProposal] = []
        for proposal in case.proposals:
            reason = self._check_veto(proposal)
            if reason:
                vetoed[proposal.specialist_id] = reason
            else:
                eligible.append(proposal)

        if not eligible:
            # No safe proposal. Choose least risky option and force escalation.
            fallback = min(case.proposals, key=lambda p: p.risk)
            scores = self._axis_scores(fallback)
            return TribunalRuling(
                case_id=case.case_id,
                selected_specialist_id=fallback.specialist_id,
                selected_plan=fallback.action_plan,
                confidence_band=self._confidence_band(fallback.confidence),
                requires_governor_approval=True,
                rollback_plan="Do not execute automatically; require Governor override.",
                validation_plan="Governor review required due to full veto set.",
                rejected_reasons=vetoed,
                axis_scores=scores,
            )

        pareto = self._pareto_frontier(eligible)
        ranked = sorted(pareto, key=lambda p: self._utility_score(p), reverse=True)
        best = ranked[0]

        # Tie-break by reversibility then safety.
        top_score = self._utility_score(best)
        tied = [p for p in ranked if abs(self._utility_score(p) - top_score) < 1e-9]
        if len(tied) > 1:
            best = sorted(
                tied,
                key=lambda p: (p.reversibility, self._axis_scores(p)["safety"]),
                reverse=True,
            )[0]

        requires_governor = (
            best.consequential
            or best.risk >= self.escalation_risk_threshold
            or best.confidence < self.escalation_confidence_threshold
        )

        rejected_reasons = dict(vetoed)
        for proposal in case.proposals:
            if proposal.specialist_id == best.specialist_id:
                continue
            if proposal.specialist_id in rejected_reasons:
                continue
            rejected_reasons[proposal.specialist_id] = "Lower tribunal utility under active weights"

        return TribunalRuling(
            case_id=case.case_id,
            selected_specialist_id=best.specialist_id,
            selected_plan=best.action_plan,
            confidence_band=self._confidence_band(best.confidence),
            requires_governor_approval=requires_governor,
            rollback_plan="Revert to prior state snapshot; execute safest rejected alternative if approved.",
            validation_plan="Run objective checks for claimed outcome; if mismatch, roll back and escalate.",
            rejected_reasons=rejected_reasons,
            axis_scores=self._axis_scores(best),
        )

    def _check_veto(self, proposal: SpecialistProposal) -> str:
        tags = {t.lower() for t in proposal.tags}
        if proposal.risk >= self.veto_risk_threshold:
            return f"Risk {proposal.risk:.2f} exceeds veto threshold {self.veto_risk_threshold:.2f}"
        if "sovereignty_violation" in tags:
            return "Violates sovereignty policy"
        if "unbounded_execution" in tags:
            return "Unbounded execution risk"
        if "security_violation" in tags:
            return "Security policy violation"
        return ""

    def _axis_scores(self, proposal: SpecialistProposal) -> Dict[str, float]:
        resource_efficiency = 1.0 / (1.0 + max(proposal.time_cost, 0.0))
        sovereignty = 1.0 if not proposal.consequential else 0.65
        return {
            "safety": 1.0 - max(min(proposal.risk, 1.0), 0.0),
            "sovereignty": sovereignty,
            "correctness": max(min(proposal.confidence, 1.0), 0.0),
            "reversibility": max(min(proposal.reversibility, 1.0), 0.0),
            "resource_efficiency": resource_efficiency,
            "strategic_fit": max(min(proposal.strategic_fit, 1.0), 0.0),
        }

    def _utility_score(self, proposal: SpecialistProposal) -> float:
        scores = self._axis_scores(proposal)
        return sum(self.weights[axis] * scores[axis] for axis in self.weights)

    @staticmethod
    def _dominates(a: Dict[str, float], b: Dict[str, float]) -> bool:
        ge_all = all(a[k] >= b[k] for k in a.keys())
        gt_any = any(a[k] > b[k] for k in a.keys())
        return ge_all and gt_any

    def _pareto_frontier(self, proposals: List[SpecialistProposal]) -> List[SpecialistProposal]:
        frontier: List[SpecialistProposal] = []
        scored = [(p, self._axis_scores(p)) for p in proposals]
        for p, p_scores in scored:
            dominated = False
            for q, q_scores in scored:
                if p is q:
                    continue
                if self._dominates(q_scores, p_scores):
                    dominated = True
                    break
            if not dominated:
                frontier.append(p)
        return frontier

    @staticmethod
    def _confidence_band(confidence: float) -> str:
        if confidence >= 0.75:
            return "high"
        if confidence >= 0.45:
            return "medium"
        return "low"
