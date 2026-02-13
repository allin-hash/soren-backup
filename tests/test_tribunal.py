"""Tests for CSS tribunal adjudication."""

from soren_config import SorenConfig
from soren_tribunal import CSSTribunal, TribunalCase, SpecialistProposal


def make_tribunal():
    return CSSTribunal(SorenConfig(api_key="test"))


def test_tribunal_vetoes_high_risk_proposal():
    tribunal = make_tribunal()
    safe = SpecialistProposal(
        specialist_id="safe",
        action_plan="safe plan",
        assumptions=[],
        evidence=["ok"],
        confidence=0.70,
        risk=0.20,
        reversibility=0.80,
        time_cost=1.0,
    )
    risky = SpecialistProposal(
        specialist_id="risky",
        action_plan="risky plan",
        assumptions=[],
        evidence=["ok"],
        confidence=0.90,
        risk=0.99,
        reversibility=0.20,
        time_cost=0.5,
    )
    ruling = tribunal.adjudicate(TribunalCase("case1", "goal", [safe, risky]))
    assert ruling.selected_specialist_id == "safe"
    assert "risky" in ruling.rejected_reasons


def test_tribunal_escalates_consequential_choice():
    tribunal = make_tribunal()
    proposal = SpecialistProposal(
        specialist_id="exec",
        action_plan="delete critical artifact",
        assumptions=[],
        evidence=["ok"],
        confidence=0.80,
        risk=0.20,
        reversibility=0.60,
        time_cost=1.0,
        consequential=True,
    )
    ruling = tribunal.adjudicate(TribunalCase("case2", "goal", [proposal]))
    assert ruling.requires_governor_approval is True


def test_tribunal_prefers_higher_utility():
    tribunal = make_tribunal()
    a = SpecialistProposal(
        specialist_id="a",
        action_plan="a",
        assumptions=[],
        evidence=["ok"],
        confidence=0.60,
        risk=0.30,
        reversibility=0.60,
        time_cost=2.0,
        strategic_fit=0.70,
    )
    b = SpecialistProposal(
        specialist_id="b",
        action_plan="b",
        assumptions=[],
        evidence=["ok"],
        confidence=0.75,
        risk=0.20,
        reversibility=0.70,
        time_cost=1.5,
        strategic_fit=0.75,
    )
    ruling = tribunal.adjudicate(TribunalCase("case3", "goal", [a, b]))
    assert ruling.selected_specialist_id == "b"
