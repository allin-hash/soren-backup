"""Tests for audit command integration into the chat loop."""
import os
import tempfile

import pytest

from soren_core import handle_audit
from soren_audit import generate_audit_report, SessionSummary


# =============================================================================
# handle_audit tests
# =============================================================================

class TestHandleAudit:
    def test_nonexistent_directory(self):
        """handle_audit with nonexistent directory returns appropriate message."""
        result = handle_audit("", log_dir="/nonexistent/path")
        assert "no log" in result.lower() or "not found" in result.lower()

    def test_empty_directory(self, tmp_path):
        """handle_audit with empty directory returns appropriate message."""
        result = handle_audit("", log_dir=str(tmp_path))
        assert "no log" in result.lower() or "no parseable" in result.lower()

    def test_log_files_but_no_sessions(self, tmp_path):
        """handle_audit with unparseable log files returns appropriate message."""
        # Create a .log file with no parseable content
        (tmp_path / "garbage.log").write_text("not a real log\n")
        result = handle_audit("", log_dir=str(tmp_path))
        assert "no parseable" in result.lower() or "no session" in result.lower()

    def test_bad_argument(self, tmp_path):
        """handle_audit with invalid argument returns usage info."""
        result = handle_audit("banana", log_dir=str(tmp_path))
        assert "unknown audit argument" in result.lower() or "usage" in result.lower()

    def test_audit_with_real_logs(self):
        """handle_audit with actual logs/ directory produces a report."""
        log_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "logs")
        if not os.path.exists(log_dir) or not os.listdir(log_dir):
            pytest.skip("No logs available")
        result = handle_audit("", log_dir=log_dir)
        assert "audit" in result.lower() or "session" in result.lower()
        assert len(result) > 50

    def test_audit_with_count_arg(self):
        """handle_audit('3') limits to 3 sessions."""
        log_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "logs")
        if not os.path.exists(log_dir) or not os.listdir(log_dir):
            pytest.skip("No logs available")
        result = handle_audit("3", log_dir=log_dir)
        assert isinstance(result, str)

    def test_audit_today_arg(self):
        """handle_audit('today') filters to today."""
        log_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "logs")
        if not os.path.exists(log_dir) or not os.listdir(log_dir):
            pytest.skip("No logs available")
        result = handle_audit("today", log_dir=log_dir)
        assert isinstance(result, str)

    def test_audit_all_arg(self):
        """handle_audit('all') shows everything."""
        log_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "logs")
        if not os.path.exists(log_dir) or not os.listdir(log_dir):
            pytest.skip("No logs available")
        result = handle_audit("all", log_dir=log_dir)
        assert isinstance(result, str)

    def test_audit_args_whitespace_tolerant(self):
        """handle_audit handles extra whitespace in args."""
        log_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "logs")
        if not os.path.exists(log_dir) or not os.listdir(log_dir):
            pytest.skip("No logs available")
        result = handle_audit("  3  ", log_dir=log_dir)
        assert isinstance(result, str)


# =============================================================================
# generate_audit_report tests
# =============================================================================

class TestGenerateAuditReport:
    def test_empty_sessions(self):
        """Report with no sessions returns appropriate message."""
        result = generate_audit_report([])
        assert "no session" in result.lower()

    def test_single_session_report(self):
        """Report with one session contains expected sections."""
        session = SessionSummary(
            session_id="abc123def456",
            start_time="2026-02-12T10:00:00",
            end_time="2026-02-12T10:30:00",
            duration_seconds=1800.0,
            tool_calls={"read_file": 5, "write_file": 3},
            tool_successes=7,
            tool_failures=1,
            total_entries=20,
            api_calls=4,
        )
        result = generate_audit_report([session])

        # Should contain report header
        assert "AUDIT REPORT" in result
        # Should contain tool names
        assert "read_file" in result
        assert "write_file" in result
        # Should contain session id
        assert "abc123def456" in result
        # Should contain reliability section
        assert "Reliability" in result or "Success rate" in result

    def test_tool_usage_percentages(self):
        """Report shows tool usage percentages."""
        session = SessionSummary(
            session_id="test_pct",
            start_time="2026-02-12T10:00:00",
            end_time="2026-02-12T10:10:00",
            duration_seconds=600.0,
            tool_calls={"read_file": 8, "write_file": 2},
            tool_successes=10,
            tool_failures=0,
            total_entries=15,
            api_calls=3,
        )
        result = generate_audit_report([session])
        assert "80%" in result  # read_file 8/10
        assert "20%" in result  # write_file 2/10

    def test_multiple_sessions(self):
        """Report with multiple sessions shows all."""
        sessions = [
            SessionSummary(
                session_id=f"session_{i}",
                start_time=f"2026-02-1{i}T10:00:00",
                end_time=f"2026-02-1{i}T10:30:00",
                duration_seconds=1800.0,
                tool_calls={"read_file": 2},
                tool_successes=2,
                tool_failures=0,
                total_entries=10,
                api_calls=2,
            )
            for i in range(1, 4)
        ]
        result = generate_audit_report(sessions)
        assert "Sessions: 3" in result
        for s in sessions:
            assert s.session_id in result

    def test_zero_duration_session(self):
        """Report handles sessions with zero duration gracefully."""
        session = SessionSummary(
            session_id="zero_dur",
            start_time="2026-02-12T10:00:00",
            end_time="2026-02-12T10:00:00",
            duration_seconds=0.0,
            tool_calls={},
            tool_successes=0,
            tool_failures=0,
            total_entries=1,
            api_calls=0,
        )
        result = generate_audit_report([session])
        assert "zero_dur" in result
        # Should not crash

    def test_no_tool_calls_session(self):
        """Report handles session with no tool calls."""
        session = SessionSummary(
            session_id="no_tools",
            start_time="2026-02-12T10:00:00",
            end_time="2026-02-12T10:05:00",
            duration_seconds=300.0,
            tool_calls={},
            tool_successes=0,
            tool_failures=0,
            total_entries=5,
            api_calls=1,
        )
        result = generate_audit_report([session])
        assert "No tool calls" in result or "no_tools" in result

    def test_custom_title(self):
        """Report uses custom title."""
        session = SessionSummary(
            session_id="title_test",
            start_time="2026-02-12T10:00:00",
            end_time="2026-02-12T10:05:00",
            duration_seconds=300.0,
            tool_calls={},
            tool_successes=0,
            tool_failures=0,
            total_entries=5,
            api_calls=1,
        )
        result = generate_audit_report([session], title="CUSTOM TITLE")
        assert "CUSTOM TITLE" in result

    def test_success_rate_calculation(self):
        """Report calculates correct success rate."""
        session = SessionSummary(
            session_id="rate_test",
            start_time="2026-02-12T10:00:00",
            end_time="2026-02-12T10:30:00",
            duration_seconds=1800.0,
            tool_calls={"shell_command": 10},
            tool_successes=9,
            tool_failures=1,
            total_entries=25,
            api_calls=5,
        )
        result = generate_audit_report([session])
        assert "90.0%" in result
        assert "9/10" in result
