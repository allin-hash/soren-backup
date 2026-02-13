#!/usr/bin/env python3
"""
soren_audit.py — Log parsing and self-audit foundation (Engine 5).

Parses Soren execution logs (JSONL and human-readable) into structured
data for session analysis, tool usage tracking, and success rate reporting.

Supports:
  - JSONL format (execution_*.jsonl) — primary, machine-parseable
  - Human-readable format (*.log) — legacy and dual-output logs
"""

import json
import os
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Dict, List, Optional


# =============================================================================
# DATA CLASSES
# =============================================================================

@dataclass
class LogEntry:
    """Single parsed log entry."""
    timestamp: str
    level: str
    event_type: str
    data: dict
    session_id: str


@dataclass
class SessionSummary:
    """Aggregated stats for one session."""
    session_id: str
    start_time: str
    end_time: str
    duration_seconds: float
    tool_calls: Dict[str, int]      # tool_name -> invocation count
    tool_successes: int
    tool_failures: int
    total_entries: int
    api_calls: int


# =============================================================================
# AUDIT READER
# =============================================================================

class AuditReader:
    """Reads and analyzes Soren execution logs."""

    def __init__(self, log_dir: str = "logs/"):
        self.log_dir = log_dir

    # -----------------------------------------------------------------
    # Public API
    # -----------------------------------------------------------------

    def parse_log_file(self, filepath: str) -> List[LogEntry]:
        """
        Parse a log file into LogEntry objects.

        Detects format by extension:
          .jsonl -> JSONL (one JSON object per line)
          .log   -> human-readable (structured text)

        Malformed lines are skipped with a warning to stderr.
        """
        if not os.path.isfile(filepath):
            return []

        if filepath.endswith(".jsonl"):
            return self._parse_jsonl(filepath)
        elif filepath.endswith(".log"):
            return self._parse_human_log(filepath)
        return []

    def get_sessions(self, days: int = 7) -> List[SessionSummary]:
        """
        Scan log files from the last N days, group entries by session_id,
        return a SessionSummary for each session.
        """
        if not os.path.isdir(self.log_dir):
            return []

        cutoff = datetime.now() - timedelta(days=days)
        all_entries: List[LogEntry] = []

        for fname in os.listdir(self.log_dir):
            fpath = os.path.join(self.log_dir, fname)
            if not os.path.isfile(fpath):
                continue
            if not (fname.endswith(".jsonl") or fname.endswith(".log")):
                continue

            # Filter by file modification time
            mtime = datetime.fromtimestamp(os.path.getmtime(fpath))
            if mtime < cutoff:
                continue

            entries = self.parse_log_file(fpath)
            all_entries.extend(entries)

        # Group by session_id
        sessions: Dict[str, List[LogEntry]] = {}
        for entry in all_entries:
            sessions.setdefault(entry.session_id, []).append(entry)

        # Build summaries
        summaries = [
            self._build_summary(sid, entries)
            for sid, entries in sessions.items()
        ]

        # Sort by start time (string comparison works for ISO-ish formats)
        summaries.sort(key=lambda s: s.start_time)
        return summaries

    def format_summary(self, summaries: List[SessionSummary]) -> str:
        """Format session summaries as human-readable text."""
        if not summaries:
            return "No sessions found."

        lines = [
            "=" * 60,
            "SOREN AUDIT — Session Summary",
            "=" * 60,
        ]

        total_tool_calls = 0
        total_api = 0
        total_success = 0
        total_failure = 0

        for s in summaries:
            lines.append(f"\nSession: {s.session_id}")
            lines.append(f"  Start:    {s.start_time}")
            lines.append(f"  End:      {s.end_time}")

            if s.duration_seconds > 0:
                mins = int(s.duration_seconds // 60)
                secs = int(s.duration_seconds % 60)
                lines.append(f"  Duration: {mins}m {secs}s")

            lines.append(f"  Entries:  {s.total_entries}")
            lines.append(f"  API calls: {s.api_calls}")

            call_count = s.tool_successes + s.tool_failures
            if call_count > 0:
                rate = s.tool_successes / call_count * 100
                lines.append(
                    f"  Tool results: {call_count} "
                    f"(success: {s.tool_successes}, "
                    f"failures: {s.tool_failures}, "
                    f"rate: {rate:.0f}%)"
                )
            else:
                lines.append("  Tool results: 0")

            if s.tool_calls:
                lines.append("  Tool breakdown:")
                for tool, count in sorted(s.tool_calls.items(), key=lambda x: -x[1]):
                    lines.append(f"    {tool}: {count}")

            total_tool_calls += call_count
            total_api += s.api_calls
            total_success += s.tool_successes
            total_failure += s.tool_failures

        lines.append(f"\n{'=' * 60}")
        lines.append(f"TOTALS ({len(summaries)} sessions)")
        lines.append(f"  API calls:  {total_api}")
        lines.append(f"  Tool calls: {total_tool_calls}")
        if total_tool_calls > 0:
            overall_rate = total_success / total_tool_calls * 100
            lines.append(
                f"  Success rate: {overall_rate:.0f}% "
                f"({total_success}/{total_tool_calls})"
            )
        lines.append("=" * 60)

        return "\n".join(lines)

    # -----------------------------------------------------------------
    # JSONL parsing
    # -----------------------------------------------------------------

    def _parse_jsonl(self, filepath: str) -> List[LogEntry]:
        """Parse JSONL file: one JSON object per line."""
        entries: List[LogEntry] = []

        with open(filepath) as f:
            for line_num, line in enumerate(f, 1):
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                    event_type = obj.get("event_type", "UNKNOWN")
                    entries.append(LogEntry(
                        timestamp=obj.get("timestamp", ""),
                        level=event_type,
                        event_type=event_type,
                        data=obj.get("data", {}),
                        session_id=obj.get("session_id", ""),
                    ))
                except json.JSONDecodeError:
                    print(
                        f"Warning: Skipping malformed JSON at "
                        f"{filepath}:{line_num}",
                        file=sys.stderr,
                    )

        return entries

    # -----------------------------------------------------------------
    # Human-readable log parsing
    # -----------------------------------------------------------------

    # Matches: [2026-02-12 10:04:00.531] EVENT_TYPE
    # or:      [10:04:00.531] EVENT_TYPE (cid:abc) ...
    _ENTRY_RE = re.compile(
        r"\[(\d{4}-\d{2}-\d{2}\s+)?(\d{2}:\d{2}:\d{2}\.\d+)\]\s+(\w+)"
    )

    def _parse_human_log(self, filepath: str) -> List[LogEntry]:
        """Parse human-readable log into LogEntry objects."""
        with open(filepath) as f:
            lines = f.readlines()

        session_id = self._extract_session_id(lines, filepath)
        base_date = self._extract_base_date(lines, filepath)

        entries: List[LogEntry] = []
        current_entry: Optional[LogEntry] = None
        current_data_lines: List[str] = []

        for line in lines:
            m = self._ENTRY_RE.match(line)
            if m:
                # Flush previous entry
                if current_entry is not None:
                    current_entry.data = self._parse_data_lines(current_data_lines)
                    entries.append(current_entry)

                date_part = m.group(1).strip() if m.group(1) else base_date
                time_part = m.group(2)
                event_type = m.group(3)

                timestamp = (
                    f"{date_part} {time_part}" if date_part else time_part
                )

                current_entry = LogEntry(
                    timestamp=timestamp,
                    level=event_type,
                    event_type=event_type,
                    data={},
                    session_id=session_id,
                )
                current_data_lines = []
            elif current_entry is not None:
                current_data_lines.append(line)

        # Flush last entry
        if current_entry is not None:
            current_entry.data = self._parse_data_lines(current_data_lines)
            entries.append(current_entry)

        return entries

    def _extract_session_id(self, lines: List[str], filepath: str) -> str:
        """Extract session ID from log header or derive from filename."""
        for line in lines[:6]:
            m = re.search(r"Session\s+([a-f0-9]{12})", line)
            if m:
                return m.group(1)
        # Fallback: use filename stem
        return os.path.splitext(os.path.basename(filepath))[0]

    def _extract_base_date(self, lines: List[str], filepath: str) -> str:
        """Extract date from log header or filename for time-only timestamps."""
        for line in lines[:6]:
            m = re.search(r"(\d{4}-\d{2}-\d{2})", line)
            if m:
                return m.group(1)
        m = re.search(r"(\d{4}-\d{2}-\d{2})", os.path.basename(filepath))
        if m:
            return m.group(1)
        return ""

    @staticmethod
    def _parse_data_lines(lines: List[str]) -> dict:
        """Parse indented key: value lines into a dict."""
        data = {}
        for line in lines:
            line = line.strip()
            if not line or line.startswith("="):
                continue
            if ":" in line:
                key, _, value = line.partition(":")
                key = key.strip().lower().replace(" ", "_")
                value = value.strip()
                if key and value:
                    data[key] = value
        return data

    # -----------------------------------------------------------------
    # Summary building
    # -----------------------------------------------------------------

    def _build_summary(
        self, session_id: str, entries: List[LogEntry]
    ) -> SessionSummary:
        """Aggregate a list of entries into a SessionSummary."""
        tool_calls: Dict[str, int] = {}
        tool_successes = 0
        tool_failures = 0
        api_calls = 0

        for entry in entries:
            if entry.event_type == "TOOL_CALL":
                tool_name = (
                    entry.data.get("tool")
                    or entry.data.get("tool_name")
                    or "unknown"
                )
                tool_calls[tool_name] = tool_calls.get(tool_name, 0) + 1

            elif entry.event_type == "TOOL_RESULT":
                status = entry.data.get("status", "")
                if status == "success":
                    tool_successes += 1
                elif status == "error":
                    tool_failures += 1

            elif entry.event_type == "API_CALL":
                api_calls += 1

        # Timestamps
        timestamps = [e.timestamp for e in entries if e.timestamp]
        start = min(timestamps) if timestamps else ""
        end = max(timestamps) if timestamps else ""

        duration = self._compute_duration(start, end)

        return SessionSummary(
            session_id=session_id,
            start_time=start,
            end_time=end,
            duration_seconds=duration,
            tool_calls=tool_calls,
            tool_successes=tool_successes,
            tool_failures=tool_failures,
            total_entries=len(entries),
            api_calls=api_calls,
        )

    @staticmethod
    def _compute_duration(start: str, end: str) -> float:
        """Compute duration in seconds between two timestamp strings."""
        if not start or not end:
            return 0.0

        formats = [
            "%Y-%m-%dT%H:%M:%S.%f",
            "%Y-%m-%dT%H:%M:%S",
            "%Y-%m-%d %H:%M:%S.%f",
            "%Y-%m-%d %H:%M:%S",
        ]
        start_dt = end_dt = None
        for fmt in formats:
            if start_dt is None:
                try:
                    start_dt = datetime.strptime(start, fmt)
                except ValueError:
                    pass
            if end_dt is None:
                try:
                    end_dt = datetime.strptime(end, fmt)
                except ValueError:
                    pass

        if start_dt and end_dt:
            return max((end_dt - start_dt).total_seconds(), 0.0)
        return 0.0


# =============================================================================
# AGGREGATE REPORT GENERATION
# =============================================================================

def generate_audit_report(
    sessions: List[SessionSummary],
    title: str = "SOREN AUDIT REPORT",
) -> str:
    """
    Generate a comprehensive audit report from session summaries.

    Includes:
    - Overview (session count, date range, total duration)
    - Tool usage breakdown (sorted by frequency, with percentages)
    - Reliability / error summary
    - Per-session details (condensed one-liners)

    Returns plain text suitable for terminal display.
    """
    if not sessions:
        return "No sessions found."

    # --- Aggregate stats ---
    total_duration = sum(s.duration_seconds for s in sessions)
    total_tool_calls: Dict[str, int] = {}
    total_successes = 0
    total_failures = 0
    total_entries = 0
    total_api = 0

    for s in sessions:
        for tool, count in s.tool_calls.items():
            total_tool_calls[tool] = total_tool_calls.get(tool, 0) + count
        total_successes += s.tool_successes
        total_failures += s.tool_failures
        total_entries += s.total_entries
        total_api += s.api_calls

    grand_total_calls = total_successes + total_failures

    # Date range
    start_times = [s.start_time for s in sessions if s.start_time]
    end_times = [s.end_time for s in sessions if s.end_time]
    date_start = min(start_times)[:10] if start_times else "?"
    date_end = max(end_times)[:10] if end_times else "?"

    # Duration formatting
    dur_h = int(total_duration // 3600)
    dur_m = int((total_duration % 3600) // 60)
    if dur_h > 0:
        dur_str = f"{dur_h}h {dur_m}m"
    else:
        dur_str = f"{dur_m}m"

    # --- Build report ---
    lines: List[str] = []

    # Header
    lines.append(f"=== {title} ===")
    if date_start == date_end:
        lines.append(f"Date: {date_start}")
    else:
        lines.append(f"Period: {date_start} -> {date_end}")
    lines.append(
        f"Sessions: {len(sessions)} | Duration: {dur_str} | "
        f"Log entries: {total_entries}"
    )
    lines.append("")

    # Tool usage breakdown
    if total_tool_calls:
        lines.append("-- Tool Usage --")
        sorted_tools = sorted(total_tool_calls.items(), key=lambda x: -x[1])
        call_sum = sum(total_tool_calls.values())
        max_name_len = max(len(name) for name, _ in sorted_tools)
        for name, count in sorted_tools:
            pct = (count / call_sum * 100) if call_sum > 0 else 0
            lines.append(f"  {name:<{max_name_len}}  {count:>3} calls  ({pct:.0f}%)")
        lines.append("")

    # Reliability
    lines.append("-- Reliability --")
    if grand_total_calls > 0:
        rate = total_successes / grand_total_calls * 100
        lines.append(
            f"  Success rate: {rate:.1f}% ({total_successes}/{grand_total_calls} tool calls)"
        )
        if total_failures > 0:
            lines.append(f"  Failures: {total_failures}")
    else:
        lines.append("  No tool calls recorded.")
    lines.append(f"  API calls: {total_api}")
    lines.append("")

    # Per-session summaries (condensed)
    lines.append("-- Sessions --")
    for s in reversed(sessions):  # Most recent first
        # Duration for this session
        sm = int(s.duration_seconds // 60)
        ss = int(s.duration_seconds % 60)
        s_dur = f"{sm}m{ss:02d}s" if sm > 0 else f"{ss}s"

        s_calls = s.tool_successes + s.tool_failures
        s_errors = s.tool_failures

        ts_display = s.start_time[:16] if len(s.start_time) >= 16 else s.start_time
        err_flag = f", {s_errors} err" if s_errors > 0 else ""

        lines.append(
            f"  [{ts_display}] {s.session_id} -- "
            f"{s_dur}, {s.total_entries} entries, "
            f"{s_calls} tools{err_flag}"
        )

    lines.append("")
    lines.append("=" * (len(title) + 8))

    return "\n".join(lines)
