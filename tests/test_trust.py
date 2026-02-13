"""Tests for soren_trust.py"""

import os
import sys
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from soren_config import SorenConfig
from soren_trust import TrustSystem, ToolTrustRecord


@pytest.fixture
def config(tmp_path):
    """Create config with tmp_path for trust data."""
    return SorenConfig(
        api_key="sk-test",
        trust_data_dir=str(tmp_path / "trust"),
        trust_auto_approve_threshold=0.8,
        trust_initial_confidence=0.0,
        trust_ema_alpha=0.3,
        trust_decay_factor=0.5,
        trust_min_observations=3,
        system_prompt_path=str(tmp_path / "prompt.txt"),
    )


@pytest.fixture
def trust(config):
    """Create a TrustSystem."""
    return TrustSystem(config)


class TestConfidenceScoring:
    """Test EMA confidence calculation."""

    def test_initial_confidence(self, trust):
        """New tools should start at initial confidence."""
        assert trust.get_confidence("new_tool") == 0.0

    def test_success_increases_confidence(self, trust):
        """Success should increase confidence."""
        old = trust.get_confidence("test_tool")
        new = trust.record_success("test_tool")
        assert new > old

    def test_failure_decreases_confidence(self, trust):
        """Failure should decrease confidence."""
        # First build some confidence
        for _ in range(5):
            trust.record_success("test_tool")
        old = trust.get_confidence("test_tool")

        new = trust.record_failure("test_tool", "test error")
        assert new < old

    def test_ema_calculation(self, trust):
        """Verify EMA formula: new = alpha * outcome + (1-alpha) * old."""
        alpha = trust.alpha

        # First success: 0.3 * 1.0 + 0.7 * 0.0 = 0.3
        conf = trust.record_success("calc_tool")
        assert abs(conf - 0.3) < 0.001

        # Second success: 0.3 * 1.0 + 0.7 * 0.3 = 0.51
        conf = trust.record_success("calc_tool")
        assert abs(conf - 0.51) < 0.001

    def test_failure_decay(self, trust):
        """Failure should apply EMA + additional decay."""
        # Build to 0.3
        trust.record_success("decay_tool")
        conf_before = trust.get_confidence("decay_tool")

        # Failure: EMA toward 0, then * decay_factor
        # EMA: 0.3 * 0.0 + 0.7 * 0.3 = 0.21
        # Decay: 0.21 * 0.5 = 0.105
        conf_after = trust.record_failure("decay_tool")
        expected = (trust.alpha * 0.0 + (1 - trust.alpha) * conf_before) * trust.decay_factor
        assert abs(conf_after - expected) < 0.001

    def test_many_successes_approach_one(self, trust):
        """Many successes should push confidence toward 1.0."""
        for _ in range(50):
            trust.record_success("reliable_tool")
        conf = trust.get_confidence("reliable_tool")
        assert conf > 0.95


class TestAutoApproval:
    """Test auto-approval logic."""

    def test_no_auto_approve_initially(self, trust):
        """Should not auto-approve with no observations."""
        should, reason = trust.should_auto_approve("new_tool")
        assert not should
        assert "insufficient" in reason.lower()

    def test_no_auto_approve_below_min_observations(self, trust):
        """Should not auto-approve below minimum observations."""
        trust.record_success("test_tool")
        trust.record_success("test_tool")
        should, reason = trust.should_auto_approve("test_tool")
        assert not should

    def test_no_auto_approve_low_confidence(self, trust):
        """Should not auto-approve with low confidence."""
        # 3 successes, 3 failures — confidence will be low
        for _ in range(3):
            trust.record_success("mixed_tool")
        for _ in range(3):
            trust.record_failure("mixed_tool")
        should, reason = trust.should_auto_approve("mixed_tool")
        assert not should

    def test_auto_approve_earned(self, trust):
        """Should auto-approve after sufficient successful operations."""
        # Need min_observations=3 and confidence >= 0.8
        for _ in range(20):
            trust.record_success("trusted_tool")
        should, reason = trust.should_auto_approve("trusted_tool")
        assert should
        assert "auto-approved" in reason.lower()


class TestPersistence:
    """Test trust state persistence."""

    def test_save_and_load(self, config):
        """Trust state should survive save/load cycle."""
        trust1 = TrustSystem(config)
        for _ in range(5):
            trust1.record_success("persistent_tool")
        conf1 = trust1.get_confidence("persistent_tool")

        # Create new instance — should load from disk
        trust2 = TrustSystem(config)
        conf2 = trust2.get_confidence("persistent_tool")
        assert abs(conf1 - conf2) < 0.001

    def test_corrupted_state_recovery(self, config):
        """Should recover from corrupted state file."""
        os.makedirs(config.trust_data_dir, exist_ok=True)
        state_path = os.path.join(config.trust_data_dir, "trust_state.json")
        with open(state_path, "w") as f:
            f.write("not valid json{{{")

        # Should not crash — starts fresh
        trust = TrustSystem(config)
        assert trust.get_confidence("any_tool") == 0.0


class TestSummary:
    """Test trust summary and display."""

    def test_empty_summary(self, trust):
        """Empty trust should produce empty summary."""
        summary = trust.get_summary()
        assert len(summary) == 0

    def test_summary_after_operations(self, trust):
        """Summary should reflect operations."""
        trust.record_success("tool_a")
        trust.record_failure("tool_b", "error")

        summary = trust.get_summary()
        assert "tool_a" in summary
        assert "tool_b" in summary
        assert summary["tool_a"]["successes"] == 1
        assert summary["tool_b"]["failures"] == 1

    def test_display_format(self, trust):
        """Display format should be human-readable."""
        trust.record_success("display_tool")
        display = trust.format_display()
        assert "display_tool" in display
        assert "confidence" in display