"""Tests for bounded policy feedback loop."""

from datetime import datetime

from soren_config import SorenConfig
from soren_policy_feedback import PolicyFeedbackLoop, ExecutionRecord, PolicyPatchProposal


def make_loop(tmp_path):
    cfg = SorenConfig(
        api_key="test",
        base_dir=str(tmp_path),
        trust_data_dir=str(tmp_path / "trust_data"),
        policy_feedback_min_records=5,
    )
    return PolicyFeedbackLoop(cfg)


def test_propose_patch_requires_min_records(tmp_path):
    loop = make_loop(tmp_path)
    records = [
        ExecutionRecord(
            task_id="t1",
            success=True,
            governor_override=False,
            uncertainty_band="low",
            timestamp=datetime.now().isoformat(),
        )
    ]
    assert loop.propose_patch(records) is None


def test_propose_patch_when_override_rate_high(tmp_path):
    loop = make_loop(tmp_path)
    records = []
    for i in range(6):
        records.append(
            ExecutionRecord(
                task_id=f"t{i}",
                success=(i % 3 != 0),
                governor_override=(i < 3),
                uncertainty_band="medium",
                failure_class="timeout" if i % 4 == 0 else None,
                timestamp=datetime.now().isoformat(),
            )
        )

    proposal = loop.propose_patch(records)
    assert proposal is not None
    assert "css_low_confidence_threshold" in proposal.changes


def test_apply_patch_updates_state(tmp_path):
    loop = make_loop(tmp_path)
    proposal = PolicyPatchProposal(
        proposal_id="p1",
        created_at=datetime.now().isoformat(),
        current_version=1,
        changes={"css_low_confidence_threshold": 0.80},
        rationale=["test"],
        predicted_impact="test",
        risk="low",
        rollback_trigger="test",
        requires_governor_approval=True,
    )
    applied = loop.apply_patch(proposal, approved=True)
    assert applied is True
    assert loop.current_policy()["css_low_confidence_threshold"] == 0.80


def test_record_and_propose_from_recent_records(tmp_path):
    loop = make_loop(tmp_path)
    for i in range(5):
        loop.record_execution(
            ExecutionRecord(
                task_id=f"task_{i}",
                success=False if i % 2 == 0 else True,
                governor_override=True if i < 3 else False,
                uncertainty_band="medium",
                failure_class="stale_assumption" if i == 0 else None,
                timestamp=datetime.now().isoformat(),
            )
        )
    proposal = loop.propose_from_recent_records()
    assert proposal is not None
