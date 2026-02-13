#!/usr/bin/env python3
"""
soren_logging.py — Structured logging for Soren.

Produces two log streams:
  1. JSON (execution.jsonl) — machine-parseable, one JSON object per line
  2. Human-readable (execution.log) — formatted for terminal/file reading

Each log entry includes:
  - timestamp (ISO 8601)
  - event_type
  - correlation_id (links related events)
  - duration_ms (for timed operations)
  - confidence_score (from trust system)
  - tool-specific fields
"""

import json
import os
import time
import uuid
from datetime import datetime
from typing import Any, Dict, Optional

from soren_config import SorenConfig


class SorenLogger:
    """Dual-format structured logger."""

    def __init__(self, config: SorenConfig):
        self.config = config
        self.log_format = config.log_format
        self.session_id = uuid.uuid4().hex[:12]

        # Create log directory
        os.makedirs(config.logs_dir, exist_ok=True)

        # Generate filenames
        timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        self.json_path = os.path.join(config.logs_dir, f"execution_{timestamp}.jsonl")
        self.human_path = os.path.join(config.logs_dir, f"execution_{timestamp}.log")

        # Write headers
        if self.log_format in ("human", "both"):
            self._write_human_header()

    def _write_human_header(self):
        """Write human-readable log header."""
        with open(self.human_path, "w") as f:
            f.write("=" * 80 + "\n")
            f.write(f"SOREN EXECUTION LOG — Session {self.session_id}\n")
            f.write("=" * 80 + "\n")
            f.write(f"Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write("=" * 80 + "\n\n")

    def log(self, event_type: str, data: Dict[str, Any],
            correlation_id: Optional[str] = None,
            duration_ms: Optional[float] = None,
            confidence: Optional[float] = None) -> str:
        """
        Log an event to both formats.

        Args:
            event_type: Type of event (TOOL_CALL, TOOL_RESULT, API_CALL, etc.)
            data: Event-specific data
            correlation_id: ID linking related events (auto-generated if None)
            duration_ms: Operation duration in milliseconds
            confidence: Trust system confidence score

        Returns:
            The correlation_id used (for chaining related events)
        """
        if correlation_id is None:
            correlation_id = uuid.uuid4().hex[:8]

        entry = {
            "timestamp": datetime.now().isoformat(),
            "session_id": self.session_id,
            "event_type": event_type,
            "correlation_id": correlation_id,
            "data": data,
        }
        if duration_ms is not None:
            entry["duration_ms"] = round(duration_ms, 2)
        if confidence is not None:
            entry["confidence"] = round(confidence, 4)

        if self.log_format in ("json", "both"):
            self._write_json(entry)
        if self.log_format in ("human", "both"):
            self._write_human(event_type, data, correlation_id, duration_ms, confidence)

        return correlation_id

    def _write_json(self, entry: dict):
        """Append JSON line to JSONL file."""
        with open(self.json_path, "a") as f:
            f.write(json.dumps(entry, default=str) + "\n")

    def _write_human(self, event_type: str, data: Dict[str, Any],
                     correlation_id: str,
                     duration_ms: Optional[float],
                     confidence: Optional[float]):
        """Append human-readable entry to log file."""
        ts = datetime.now().strftime("%H:%M:%S.%f")[:-3]

        with open(self.human_path, "a") as f:
            f.write(f"[{ts}] {event_type} (cid:{correlation_id})")
            if duration_ms is not None:
                f.write(f" [{duration_ms:.1f}ms]")
            if confidence is not None:
                f.write(f" [conf:{confidence:.3f}]")
            f.write("\n")

            # Format data based on event type
            self._format_human_data(f, event_type, data)
            f.write("\n")

    def _format_human_data(self, f, event_type: str, data: Dict[str, Any]):
        """Format event data for human reading."""
        if event_type == "TOOL_CALL":
            f.write(f"  Tool: {data.get('tool_name', '?')}\n")
            inputs = data.get("inputs", {})
            if inputs:
                for k, v in inputs.items():
                    v_str = str(v)
                    if len(v_str) > 200:
                        v_str = v_str[:200] + "...[truncated]"
                    f.write(f"  {k}: {v_str}\n")

        elif event_type == "TOOL_RESULT":
            f.write(f"  Tool: {data.get('tool_name', '?')}\n")
            f.write(f"  Status: {data.get('status', '?')}\n")
            result = str(data.get("result", ""))
            if len(result) > 500:
                result = result[:500] + "...[truncated]"
            f.write(f"  Result: {result}\n")

        elif event_type == "API_CALL":
            f.write(f"  Model: {data.get('model', '?')}\n")
            f.write(f"  Stop: {data.get('stop_reason', '?')}\n")
            f.write(f"  Iteration: {data.get('iteration', '?')}/{data.get('max_iterations', '?')}\n")

        elif event_type == "TOKEN_USAGE":
            f.write(f"  In: {data.get('input_tokens', 0)} Out: {data.get('output_tokens', 0)}\n")
            f.write(f"  Session total: {data.get('session_total', 0)}\n")

        elif event_type == "USER_INPUT":
            text = str(data.get("text", ""))
            if len(text) > 300:
                text = text[:300] + "...[truncated]"
            f.write(f"  Input: {text}\n")

        elif event_type == "ASSISTANT_RESPONSE":
            text = str(data.get("text", ""))
            if len(text) > 300:
                text = text[:300] + "...[truncated]"
            f.write(f"  Response: {text}\n")

        elif event_type == "CONFIRMATION":
            f.write(f"  Operation: {data.get('operation_type', '?')}\n")
            f.write(f"  Decision: {data.get('decision', '?')}\n")

        elif event_type == "TRUST_UPDATE":
            f.write(f"  Tool: {data.get('tool_name', '?')}\n")
            f.write(f"  Outcome: {data.get('outcome', '?')}\n")
            f.write(f"  New confidence: {data.get('new_confidence', '?')}\n")

        elif event_type == "HALT":
            f.write(f"  Iteration: {data.get('iteration', '?')}\n")
            f.write(f"  Reason: {data.get('reason', '?')}\n")
            if "halted_before_tool" in data:
                f.write(f"  Halted before tool: {data.get('halted_before_tool')}\n")

        elif event_type in ("SESSION_START", "SESSION_END", "ERROR"):
            for k, v in data.items():
                f.write(f"  {k}: {v}\n")

        else:
            for k, v in data.items():
                f.write(f"  {k}: {v}\n")

    @property
    def log_paths(self) -> Dict[str, str]:
        """Return paths to active log files."""
        paths = {}
        if self.log_format in ("json", "both"):
            paths["json"] = self.json_path
        if self.log_format in ("human", "both"):
            paths["human"] = self.human_path
        return paths


class Timer:
    """Context manager for timing operations."""

    def __init__(self):
        self.start_time: float = 0
        self.duration_ms: float = 0

    def __enter__(self):
        self.start_time = time.perf_counter()
        return self

    def __exit__(self, *args):
        self.duration_ms = (time.perf_counter() - self.start_time) * 1000