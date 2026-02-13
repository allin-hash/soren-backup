"""Tests for soren_logging.py"""

import os
import sys
import json
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from soren_config import SorenConfig
from soren_logging import SorenLogger, Timer


@pytest.fixture
def config(tmp_path):
    return SorenConfig(
        api_key="sk-test",
        logs_dir=str(tmp_path / "logs"),
        log_format="both",
        system_prompt_path=str(tmp_path / "prompt.txt"),
    )


@pytest.fixture
def logger(config):
    return SorenLogger(config)


class TestLogger:
    """Test dual-format logging."""

    def test_creates_log_files(self, logger):
        """Should create both JSON and human log files."""
        paths = logger.log_paths
        assert "json" in paths
        assert "human" in paths
        assert os.path.exists(paths["human"])

    def test_json_log_entry(self, logger):
        """Should write valid JSONL entries."""
        logger.log("TEST_EVENT", {"key": "value"})

        with open(logger.json_path) as f:
            line = f.readline().strip()
        entry = json.loads(line)
        assert entry["event_type"] == "TEST_EVENT"
        assert entry["data"]["key"] == "value"
        assert "timestamp" in entry
        assert "session_id" in entry
        assert "correlation_id" in entry

    def test_human_log_entry(self, logger):
        """Should write human-readable entries."""
        logger.log("TEST_EVENT", {"key": "value"})

        with open(logger.human_path) as f:
            content = f.read()
        assert "TEST_EVENT" in content

    def test_correlation_id_returned(self, logger):
        """Should return correlation ID for chaining."""
        cid = logger.log("EVENT_A", {"step": 1})
        assert isinstance(cid, str)
        assert len(cid) > 0

    def test_correlation_id_chaining(self, logger):
        """Should use provided correlation ID."""
        cid = logger.log("EVENT_A", {"step": 1})
        logger.log("EVENT_B", {"step": 2}, correlation_id=cid)

        # Both entries should have same correlation ID
        with open(logger.json_path) as f:
            lines = f.readlines()
        entries = [json.loads(line) for line in lines]
        assert entries[0]["correlation_id"] == entries[1]["correlation_id"]

    def test_duration_logged(self, logger):
        """Should log duration when provided."""
        logger.log("TIMED_EVENT", {"op": "test"}, duration_ms=42.5)

        with open(logger.json_path) as f:
            entry = json.loads(f.readline())
        assert entry["duration_ms"] == 42.5

    def test_confidence_logged(self, logger):
        """Should log confidence when provided."""
        logger.log("TRUST_EVENT", {"tool": "test"}, confidence=0.85)

        with open(logger.json_path) as f:
            entry = json.loads(f.readline())
        assert entry["confidence"] == 0.85

    def test_json_only_format(self, config):
        """JSON-only format should not create human log."""
        config.log_format = "json"
        logger = SorenLogger(config)
        paths = logger.log_paths
        assert "json" in paths
        assert "human" not in paths

    def test_human_only_format(self, config):
        """Human-only format should not create JSON log."""
        config.log_format = "human"
        logger = SorenLogger(config)
        paths = logger.log_paths
        assert "human" in paths
        assert "json" not in paths


class TestTimer:
    """Test Timer context manager."""

    def test_measures_duration(self):
        """Should measure elapsed time."""
        import time
        with Timer() as t:
            time.sleep(0.05)
        assert t.duration_ms >= 40  # Allow some slack
        assert t.duration_ms < 200  # But not too much

    def test_zero_duration(self):
        """Should handle near-zero duration."""
        with Timer() as t:
            pass
        assert t.duration_ms >= 0
        assert t.duration_ms < 10


class TestToolEventLogging:
    """Test logging of specific event types."""

    def test_tool_call_format(self, logger):
        """TOOL_CALL should log tool name and inputs."""
        logger.log("TOOL_CALL", {
            "tool_name": "read_file",
            "inputs": {"filepath": "test.txt"},
            "iteration": 1,
            "max_iterations": 10,
        })

        with open(logger.human_path) as f:
            content = f.read()
        assert "read_file" in content
        assert "test.txt" in content

    def test_tool_result_format(self, logger):
        """TOOL_RESULT should log result and status."""
        logger.log("TOOL_RESULT", {
            "tool_name": "read_file",
            "result": "file contents here",
            "status": "success",
        })

        with open(logger.human_path) as f:
            content = f.read()
        assert "success" in content

    def test_error_format(self, logger):
        """ERROR should log error details."""
        logger.log("ERROR", {
            "error_type": "ConnectionError",
            "message": "Could not connect",
        })

        with open(logger.human_path) as f:
            content = f.read()
        assert "ConnectionError" in content