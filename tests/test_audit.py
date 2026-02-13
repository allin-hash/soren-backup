#!/usr/bin/env python3
"""Tests for soren_audit.py — log parsing and session summary."""

import json
import os
import sys
import tempfile
import shutil
import unittest

# Ensure project root is importable
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from soren_audit import AuditReader, LogEntry, SessionSummary


class TestParseJsonl(unittest.TestCase):
    """JSONL log parsing."""

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.reader = AuditReader(self.tmpdir)

    def tearDown(self):
        shutil.rmtree(self.tmpdir)

    def _write_jsonl(self, filename, lines):
        path = os.path.join(self.tmpdir, filename)
        with open(path, "w") as f:
            for line in lines:
                f.write(json.dumps(line) + "\n")
        return path

    def test_parse_well_formed_jsonl(self):
        """A well-formed JSON line produces a correct LogEntry."""
        path = self._write_jsonl("test.jsonl", [
            {
                "timestamp": "2026-02-12T10:00:00.123456",
                "session_id": "abc123def456",
                "event_type": "TOOL_CALL",
                "correlation_id": "cid001",
                "data": {"tool_name": "read_file", "inputs": {"filepath": "foo.py"}},
            }
        ])

        entries = self.reader.parse_log_file(path)

        self.assertEqual(len(entries), 1)
        e = entries[0]
        self.assertIsInstance(e, LogEntry)
        self.assertEqual(e.timestamp, "2026-02-12T10:00:00.123456")
        self.assertEqual(e.event_type, "TOOL_CALL")
        self.assertEqual(e.level, "TOOL_CALL")
        self.assertEqual(e.session_id, "abc123def456")
        self.assertEqual(e.data["tool_name"], "read_file")

    def test_malformed_json_skipped(self):
        """Malformed JSON lines are skipped without crashing."""
        path = os.path.join(self.tmpdir, "bad.jsonl")
        with open(path, "w") as f:
            f.write('{"timestamp":"2026-01-01T00:00:00","event_type":"OK","data":{},"session_id":"s1"}\n')
            f.write("THIS IS NOT JSON\n")
            f.write('{"timestamp":"2026-01-01T00:01:00","event_type":"OK2","data":{},"session_id":"s1"}\n')
            f.write("\n")  # blank line
            f.write("{truncated json\n")

        entries = self.reader.parse_log_file(path)

        # Only the 2 valid lines should parse
        self.assertEqual(len(entries), 2)
        self.assertEqual(entries[0].event_type, "OK")
        self.assertEqual(entries[1].event_type, "OK2")

    def test_empty_jsonl(self):
        """Empty JSONL file returns empty list."""
        path = os.path.join(self.tmpdir, "empty.jsonl")
        with open(path, "w") as f:
            pass

        entries = self.reader.parse_log_file(path)
        self.assertEqual(entries, [])

    def test_missing_fields_use_defaults(self):
        """Missing fields in JSON produce entries with defaults, not crashes."""
        path = self._write_jsonl("minimal.jsonl", [
            {"data": {"key": "value"}},
        ])

        entries = self.reader.parse_log_file(path)
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0].event_type, "UNKNOWN")
        self.assertEqual(entries[0].session_id, "")


class TestParseHumanLog(unittest.TestCase):
    """Human-readable log parsing."""

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.reader = AuditReader(self.tmpdir)

    def tearDown(self):
        shutil.rmtree(self.tmpdir)

    def _write_log(self, filename, content):
        path = os.path.join(self.tmpdir, filename)
        with open(path, "w") as f:
            f.write(content)
        return path

    def test_parse_old_format(self):
        """Parse the pre-SorenLogger human log format."""
        content = """\
================================================================================
SOREN EXECUTION LOG
================================================================================
Session started: 2026-02-12 09:38:58
================================================================================

[2026-02-12 09:39:24.072] USER_INPUT
  Input: Hello

[2026-02-12 09:39:28.183] API_CALL
  Iteration: 1/10
  Model: claude-sonnet-4-5-20250929
  Stop Reason: end_turn

[2026-02-12 09:39:28.183] TOOL_CALL
  Tool: read_file
  Iteration: 1/10

[2026-02-12 09:39:28.184] TOOL_RESULT
  Tool: read_file
  Status: success
"""
        path = self._write_log("soren_execution_log_2026-02-12_09-38-58.log", content)
        entries = self.reader.parse_log_file(path)

        self.assertEqual(len(entries), 4)
        self.assertEqual(entries[0].event_type, "USER_INPUT")
        self.assertEqual(entries[1].event_type, "API_CALL")
        self.assertEqual(entries[2].event_type, "TOOL_CALL")
        self.assertEqual(entries[2].data.get("tool"), "read_file")
        self.assertEqual(entries[3].event_type, "TOOL_RESULT")
        self.assertEqual(entries[3].data.get("status"), "success")

    def test_parse_new_format_with_session_id(self):
        """Parse SorenLogger format with session ID in header."""
        content = """\
================================================================================
SOREN EXECUTION LOG — Session 77bf72376bb3
================================================================================
Started: 2026-02-12 14:01:09
================================================================================

[14:01:10.100] TOOL_CALL (cid:abc12345)
  Tool: write_file
  filepath: test.txt

[14:01:10.200] TOOL_RESULT (cid:abc12345)
  Tool: write_file
  Status: error
  Result: Permission denied
"""
        path = self._write_log("execution_2026-02-12_14-01-09.log", content)
        entries = self.reader.parse_log_file(path)

        self.assertEqual(len(entries), 2)
        self.assertEqual(entries[0].session_id, "77bf72376bb3")
        self.assertEqual(entries[0].data.get("tool"), "write_file")
        self.assertEqual(entries[1].data.get("status"), "error")


class TestGetSessions(unittest.TestCase):
    """Session grouping and summary building."""

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.reader = AuditReader(self.tmpdir)

    def tearDown(self):
        shutil.rmtree(self.tmpdir)

    def _write_jsonl(self, filename, lines):
        path = os.path.join(self.tmpdir, filename)
        with open(path, "w") as f:
            for line in lines:
                f.write(json.dumps(line) + "\n")
        return path

    def test_group_entries_by_session(self):
        """Entries from different sessions produce separate summaries."""
        self._write_jsonl("test.jsonl", [
            {"timestamp": "2026-02-12T10:00:00", "session_id": "session_a",
             "event_type": "API_CALL", "data": {}},
            {"timestamp": "2026-02-12T10:00:01", "session_id": "session_a",
             "event_type": "TOOL_CALL", "data": {"tool_name": "read_file"}},
            {"timestamp": "2026-02-12T10:00:02", "session_id": "session_a",
             "event_type": "TOOL_RESULT", "data": {"status": "success"}},
            {"timestamp": "2026-02-12T11:00:00", "session_id": "session_b",
             "event_type": "API_CALL", "data": {}},
            {"timestamp": "2026-02-12T11:00:01", "session_id": "session_b",
             "event_type": "TOOL_CALL", "data": {"tool_name": "write_file"}},
            {"timestamp": "2026-02-12T11:00:02", "session_id": "session_b",
             "event_type": "TOOL_RESULT", "data": {"status": "error"}},
        ])

        summaries = self.reader.get_sessions(days=30)

        self.assertEqual(len(summaries), 2)

        # Session A
        sa = next(s for s in summaries if s.session_id == "session_a")
        self.assertEqual(sa.api_calls, 1)
        self.assertEqual(sa.tool_calls, {"read_file": 1})
        self.assertEqual(sa.tool_successes, 1)
        self.assertEqual(sa.tool_failures, 0)
        self.assertEqual(sa.total_entries, 3)

        # Session B
        sb = next(s for s in summaries if s.session_id == "session_b")
        self.assertEqual(sb.tool_calls, {"write_file": 1})
        self.assertEqual(sb.tool_successes, 0)
        self.assertEqual(sb.tool_failures, 1)

    def test_duration_calculated(self):
        """Duration is computed from first to last timestamp."""
        self._write_jsonl("dur.jsonl", [
            {"timestamp": "2026-02-12T10:00:00", "session_id": "s1",
             "event_type": "SESSION_START", "data": {}},
            {"timestamp": "2026-02-12T10:05:30", "session_id": "s1",
             "event_type": "SESSION_END", "data": {}},
        ])

        summaries = self.reader.get_sessions(days=30)
        self.assertEqual(len(summaries), 1)
        self.assertAlmostEqual(summaries[0].duration_seconds, 330.0, places=0)

    def test_empty_log_dir(self):
        """Empty log directory returns empty list."""
        summaries = self.reader.get_sessions()
        self.assertEqual(summaries, [])

    def test_nonexistent_log_dir(self):
        """Nonexistent log directory returns empty list."""
        reader = AuditReader("/tmp/does_not_exist_soren_test")
        summaries = reader.get_sessions()
        self.assertEqual(summaries, [])

    def test_multiple_tool_types_counted(self):
        """Multiple different tools are counted separately."""
        self._write_jsonl("multi.jsonl", [
            {"timestamp": "2026-02-12T10:00:00", "session_id": "s1",
             "event_type": "TOOL_CALL", "data": {"tool_name": "read_file"}},
            {"timestamp": "2026-02-12T10:00:01", "session_id": "s1",
             "event_type": "TOOL_CALL", "data": {"tool_name": "read_file"}},
            {"timestamp": "2026-02-12T10:00:02", "session_id": "s1",
             "event_type": "TOOL_CALL", "data": {"tool_name": "write_file"}},
            {"timestamp": "2026-02-12T10:00:03", "session_id": "s1",
             "event_type": "TOOL_RESULT", "data": {"status": "success"}},
            {"timestamp": "2026-02-12T10:00:04", "session_id": "s1",
             "event_type": "TOOL_RESULT", "data": {"status": "success"}},
            {"timestamp": "2026-02-12T10:00:05", "session_id": "s1",
             "event_type": "TOOL_RESULT", "data": {"status": "error"}},
        ])

        summaries = self.reader.get_sessions(days=30)
        s = summaries[0]
        self.assertEqual(s.tool_calls, {"read_file": 2, "write_file": 1})
        self.assertEqual(s.tool_successes, 2)
        self.assertEqual(s.tool_failures, 1)


class TestFormatSummary(unittest.TestCase):
    """Summary formatting."""

    def test_format_produces_readable_output(self):
        """format_summary produces structured, readable text."""
        reader = AuditReader()
        summaries = [
            SessionSummary(
                session_id="abc123def456",
                start_time="2026-02-12T10:00:00",
                end_time="2026-02-12T10:05:30",
                duration_seconds=330.0,
                tool_calls={"read_file": 5, "write_file": 2},
                tool_successes=6,
                tool_failures=1,
                total_entries=20,
                api_calls=4,
            ),
        ]

        output = reader.format_summary(summaries)

        self.assertIn("SOREN AUDIT", output)
        self.assertIn("abc123def456", output)
        self.assertIn("5m 30s", output)
        self.assertIn("read_file: 5", output)
        self.assertIn("write_file: 2", output)
        self.assertIn("API calls:", output)
        self.assertIn("86%", output)  # 6/7 = 85.7% -> 86%
        self.assertIn("TOTALS", output)

    def test_format_empty_summaries(self):
        """Empty summaries list produces 'No sessions found.'"""
        reader = AuditReader()
        output = reader.format_summary([])
        self.assertEqual(output, "No sessions found.")

    def test_format_session_with_no_tools(self):
        """Session with zero tool calls doesn't crash."""
        reader = AuditReader()
        summaries = [
            SessionSummary(
                session_id="empty_session",
                start_time="2026-02-12T10:00:00",
                end_time="2026-02-12T10:00:01",
                duration_seconds=1.0,
                tool_calls={},
                tool_successes=0,
                tool_failures=0,
                total_entries=2,
                api_calls=1,
            ),
        ]

        output = reader.format_summary(summaries)
        self.assertIn("Tool results: 0", output)
        self.assertIn("empty_session", output)


if __name__ == "__main__":
    unittest.main()
