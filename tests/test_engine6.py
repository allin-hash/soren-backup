"""Tests for soren_engine6.py"""

import os
import sys
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from soren_config import SorenConfig
from soren_engine6 import (
    Engine6,
    GapFinding,
    GapAnalysisResult,
    MeasurementRecord,
    BlindSpotTracker,
    GAP_ANALYSIS_PROMPTS,
    SEVERITY_LEVELS,
    SEVERITY_LABELS,
)


@pytest.fixture
def config(tmp_path):
    return SorenConfig(
        api_key="sk-test",
        trust_data_dir=str(tmp_path / "trust"),
        system_prompt_path=str(tmp_path / "prompt.txt"),
        engine6_max_improvement_iterations=3,
        engine6_measurement_frequency=5,
    )


@pytest.fixture
def engine(config):
    return Engine6(config)


class TestGapAnalysisPrompts:
    """Test gap analysis prompt system."""

    def test_all_categories_present(self):
        """Should have prompts for all key categories."""
        expected = {"error_handling", "security", "assumptions", "performance", "architecture"}
        assert set(GAP_ANALYSIS_PROMPTS.keys()) == expected

    def test_prompts_non_empty(self):
        """All prompts should be non-empty strings."""
        for name, config in GAP_ANALYSIS_PROMPTS.items():
            assert len(config["prompt"]) > 50
            assert config["category"] == name

    def test_get_prompts_with_context(self, engine):
        """Should prepend context to prompts."""
        prompts = engine.get_gap_analysis_prompts("def hello(): pass")
        for name, prompt in prompts.items():
            assert "def hello(): pass" in prompt


class TestSeverityRatings:
    """Test severity rating system."""

    def test_all_levels_defined(self):
        """Should have 5 severity levels."""
        assert len(SEVERITY_LEVELS) == 5
        assert len(SEVERITY_LABELS) == 5

    def test_levels_1_to_5(self):
        """Levels should be 1 through 5."""
        for i in range(1, 6):
            assert i in SEVERITY_LEVELS
            assert i in SEVERITY_LABELS

    def test_stars_increase(self):
        """Higher severity should have more stars."""
        for i in range(1, 5):
            assert len(SEVERITY_LEVELS[i]) < len(SEVERITY_LEVELS[i + 1])


class TestFindingsReview:
    """Test findings formatting and selection."""

    def make_findings(self):
        return [
            GapFinding("security", "SQL injection possible", 5, "Use parameterized queries", "small"),
            GapFinding("performance", "O(n²) loop", 2, "Use hash map", "medium"),
            GapFinding("error_handling", "Missing try/catch", 4, "Add error handling", "trivial"),
        ]

    def test_format_findings(self, engine):
        """Should format findings with severity ratings."""
        findings = self.make_findings()
        output = engine.format_findings_for_review(findings)
        assert "ENGINE 6" in output
        assert "SQL injection" in output
        assert "⭐⭐⭐⭐⭐" in output  # Severity 5

    def test_format_empty_findings(self, engine):
        """Should handle empty findings."""
        output = engine.format_findings_for_review([])
        assert "no findings" in output.lower()

    def test_select_all(self, engine):
        """'all' should select all findings."""
        findings = self.make_findings()
        selected = engine.select_findings(findings, "all")
        assert len(selected) == 3
        assert all(f.selected for f in selected)

    def test_select_none(self, engine):
        """'none' should select no findings."""
        findings = self.make_findings()
        selected = engine.select_findings(findings, "none")
        assert len(selected) == 0

    def test_select_specific(self, engine):
        """Should select specific findings by number."""
        findings = self.make_findings()
        selected = engine.select_findings(findings, "1,3")
        assert len(selected) == 2

    def test_select_invalid(self, engine):
        """Invalid selection should return empty."""
        findings = self.make_findings()
        selected = engine.select_findings(findings, "not a number")
        assert len(selected) == 0


class TestMeasurement:
    """Test measurement tracking."""

    def test_measurement_frequency(self, engine):
        """Should trigger measurement every N features."""
        # Frequency is 5
        for i in range(4):
            assert not engine.should_measure()
        assert engine.should_measure()  # 5th call

    def test_record_measurement(self, engine):
        """Should record and persist measurements."""
        record = MeasurementRecord(
            feature_name="test_feature",
            sonnet_findings_count=5,
            opus_findings_count=8,
            overlap_count=4,
            sonnet_only_count=1,
            opus_only_count=4,
            accuracy_score=0.5,
            blind_spots=["security", "architecture"],
        )
        engine.record_measurement(record)
        assert len(engine.measurements) == 1

    def test_measurement_summary(self, engine):
        """Should produce summary of measurements."""
        for i in range(3):
            engine.record_measurement(MeasurementRecord(
                feature_name=f"feature_{i}",
                accuracy_score=0.5 + i * 0.1,
            ))

        summary = engine.get_measurement_summary()
        assert summary["total_measurements"] == 3
        assert 0.5 <= summary["average_accuracy"] <= 0.7

    def test_empty_measurement_summary(self, engine):
        """Should handle empty measurements."""
        summary = engine.get_measurement_summary()
        assert summary["total_measurements"] == 0


class TestBlindSpotTracker:
    """Test blind spot tracking."""

    def test_initial_taxonomy(self, config):
        """Should have initial blind spot categories."""
        tracker = BlindSpotTracker(config)
        assert len(tracker.entries) > 0
        assert "context_loss" in tracker.entries

    def test_record_new_blind_spot(self, config):
        """Should record new blind spot categories."""
        tracker = BlindSpotTracker(config)
        tracker.record("new_category", "A new type of blind spot", "example 1")
        assert "new_category" in tracker.entries
        assert tracker.entries["new_category"].frequency == 1

    def test_record_existing_increments(self, config):
        """Should increment frequency for existing categories."""
        tracker = BlindSpotTracker(config)
        tracker.record("context_loss", "Known issue", "new example")
        assert tracker.entries["context_loss"].frequency == 1
        tracker.record("context_loss", "Known issue", "another example")
        assert tracker.entries["context_loss"].frequency == 2

    def test_summary_sorted_by_frequency(self, config):
        """Summary should be sorted by frequency (highest first)."""
        tracker = BlindSpotTracker(config)
        tracker.record("rare", "Rare issue")
        tracker.record("common", "Common issue")
        tracker.record("common", "Common issue")
        tracker.record("common", "Common issue")

        summary = tracker.get_summary()
        assert summary[0]["category"] == "common"

    def test_persistence(self, config):
        """Blind spots should persist across instances."""
        tracker1 = BlindSpotTracker(config)
        tracker1.record("test_spot", "Test", "example")

        tracker2 = BlindSpotTracker(config)
        assert "test_spot" in tracker2.entries
        assert tracker2.entries["test_spot"].frequency == 1