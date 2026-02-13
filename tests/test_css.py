"""Tests for CSS execution contract policy engine."""

from datetime import datetime, timedelta

from soren_config import SorenConfig
from soren_css import (
    CSSPolicyEngine,
    ClaimType,
    UncertaintyBand,
    ActionBand,
    FailureClass,
)


def make_policy() -> CSSPolicyEngine:
    return CSSPolicyEngine(SorenConfig(api_key="test"))


def test_irreversible_tool_requires_confirmation():
    policy = make_policy()
    decision = policy.evaluate_tool_operation("delete_file", UncertaintyBand.LOW)
    assert decision.requires_governor_approval is True
    assert decision.action_band == ActionBand.REQUIRE_CONFIRMATION


def test_high_uncertainty_routes_to_halt():
    policy = make_policy()
    decision = policy.evaluate_tool_operation("read_file", UncertaintyBand.HIGH)
    assert decision.action_band == ActionBand.HALT


def test_evidence_contract_security_requires_two_artifacts():
    policy = make_policy()
    ok, missing = policy.validate_evidence(ClaimType.SECURITY, ["result: ok"])
    assert ok is False
    assert missing


def test_failure_taxonomy_timeout():
    policy = make_policy()
    cls = policy.classify_failure("Operation timed out after 30 seconds")
    assert cls == FailureClass.TIMEOUT


def test_freshness_required_for_volatile_domain_when_stale():
    policy = make_policy()
    stale = (datetime.now() - timedelta(hours=48)).isoformat()
    assert policy.requires_freshness_check("news monitoring", stale) is True


def test_freshness_not_required_for_nonvolatile_domain():
    policy = make_policy()
    assert policy.requires_freshness_check("local file organization", None) is False
