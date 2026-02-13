#!/usr/bin/env python3
"""
soren_trust.py — Per-operation trust system with confidence scoring.

Each tool operation type (read_file, write_file, get_current_time) has its own
confidence score tracked via exponential moving average (EMA).

Confidence grows with successful operations and decays on failures.
When confidence exceeds the auto-approve threshold AND minimum observations
are met, HITL confirmation is skipped for that operation type.
"""

import json
import os
import time
from dataclasses import dataclass, field, asdict
from typing import Dict, Optional, Tuple

from soren_config import SorenConfig


@dataclass
class ToolTrustRecord:
    """Trust metrics for a single tool/operation type."""
    tool_name: str
    confidence: float = 0.0
    total_successes: int = 0
    total_failures: int = 0
    total_observations: int = 0
    last_updated: float = 0.0
    last_failure_reason: str = ""

    @property
    def success_rate(self) -> float:
        """Raw success rate (not used for auto-approve, just for display)."""
        if self.total_observations == 0:
            return 0.0
        return self.total_successes / self.total_observations


@dataclass
class TrustState:
    """Complete trust state across all tools."""
    tools: Dict[str, ToolTrustRecord] = field(default_factory=dict)
    global_operations: int = 0
    created_at: float = field(default_factory=time.time)
    version: str = "1.0"


class TrustSystem:
    """
    Per-operation trust tracking with EMA confidence scoring.

    Confidence formula (EMA):
        new_confidence = alpha * outcome + (1 - alpha) * old_confidence
        where outcome = 1.0 for success, 0.0 for failure

    On failure, additional decay is applied:
        confidence *= decay_factor

    Auto-approve requires:
        1. confidence >= threshold
        2. total_observations >= min_observations
    """

    def __init__(self, config: SorenConfig):
        self.config = config
        self.alpha = config.trust_ema_alpha
        self.decay_factor = config.trust_decay_factor
        self.threshold = config.trust_auto_approve_threshold
        self.min_observations = config.trust_min_observations
        self.initial_confidence = config.trust_initial_confidence

        self.state = TrustState()
        self._persistence_path = os.path.join(config.trust_data_dir, "trust_state.json")

        # Load existing state if available
        self._load()

    def _ensure_tool(self, tool_name: str) -> ToolTrustRecord:
        """Get or create trust record for a tool."""
        if tool_name not in self.state.tools:
            self.state.tools[tool_name] = ToolTrustRecord(
                tool_name=tool_name,
                confidence=self.initial_confidence,
            )
        return self.state.tools[tool_name]

    def record_success(self, tool_name: str) -> float:
        """
        Record a successful tool execution.

        Returns:
            New confidence score
        """
        record = self._ensure_tool(tool_name)
        record.total_successes += 1
        record.total_observations += 1
        record.confidence = self.alpha * 1.0 + (1 - self.alpha) * record.confidence
        record.last_updated = time.time()
        self.state.global_operations += 1
        self._save()
        return record.confidence

    def record_failure(self, tool_name: str, reason: str = "") -> float:
        """
        Record a failed tool execution. Applies EMA update + decay penalty.

        Returns:
            New confidence score
        """
        record = self._ensure_tool(tool_name)
        record.total_failures += 1
        record.total_observations += 1
        record.last_failure_reason = reason

        # EMA update toward 0
        record.confidence = self.alpha * 0.0 + (1 - self.alpha) * record.confidence
        # Additional decay penalty
        record.confidence *= self.decay_factor

        record.last_updated = time.time()
        self.state.global_operations += 1
        self._save()
        return record.confidence

    def should_auto_approve(self, tool_name: str) -> Tuple[bool, str]:
        """
        Check if a tool operation should be auto-approved.

        Returns:
            (should_approve, reason_string)
        """
        record = self._ensure_tool(tool_name)

        if record.total_observations < self.min_observations:
            return False, (
                f"Insufficient observations: {record.total_observations}/{self.min_observations}"
            )

        if record.confidence < self.threshold:
            return False, (
                f"Confidence {record.confidence:.3f} below threshold {self.threshold:.3f}"
            )

        return True, (
            f"Auto-approved: confidence {record.confidence:.3f} >= {self.threshold:.3f} "
            f"with {record.total_observations} observations"
        )

    def get_confidence(self, tool_name: str) -> float:
        """Get current confidence for a tool."""
        record = self._ensure_tool(tool_name)
        return record.confidence

    def get_summary(self) -> Dict[str, dict]:
        """Get human-readable summary of all trust metrics."""
        summary = {}
        for name, record in self.state.tools.items():
            auto_approve, reason = self.should_auto_approve(name)
            summary[name] = {
                "confidence": round(record.confidence, 4),
                "success_rate": round(record.success_rate, 4),
                "observations": record.total_observations,
                "successes": record.total_successes,
                "failures": record.total_failures,
                "auto_approve": auto_approve,
                "auto_approve_reason": reason,
            }
        return summary

    def format_display(self) -> str:
        """Format trust metrics for terminal display."""
        if not self.state.tools:
            return "  Trust: No operations recorded yet"

        lines = ["  Trust Metrics:"]
        for name, record in sorted(self.state.tools.items()):
            auto, _ = self.should_auto_approve(name)
            status = "✅" if auto else "🔒"
            lines.append(
                f"    {status} {name}: confidence={record.confidence:.3f} "
                f"({record.total_successes}✓/{record.total_failures}✗ "
                f"of {record.total_observations} ops)"
            )
        return "\n".join(lines)

    def _save(self):
        """Persist trust state to disk."""
        try:
            os.makedirs(os.path.dirname(self._persistence_path), exist_ok=True)
            data = {
                "version": self.state.version,
                "created_at": self.state.created_at,
                "global_operations": self.state.global_operations,
                "tools": {
                    name: asdict(record)
                    for name, record in self.state.tools.items()
                },
            }
            # Atomic write
            tmp_path = self._persistence_path + ".tmp"
            with open(tmp_path, "w") as f:
                json.dump(data, f, indent=2)
            os.replace(tmp_path, self._persistence_path)
        except Exception:
            pass  # Trust persistence is best-effort

    def _load(self):
        """Load trust state from disk."""
        if not os.path.exists(self._persistence_path):
            return
        try:
            with open(self._persistence_path, "r") as f:
                data = json.load(f)

            self.state.version = data.get("version", "1.0")
            self.state.created_at = data.get("created_at", time.time())
            self.state.global_operations = data.get("global_operations", 0)

            for name, tool_data in data.get("tools", {}).items():
                self.state.tools[name] = ToolTrustRecord(
                    tool_name=tool_data["tool_name"],
                    confidence=tool_data.get("confidence", 0.0),
                    total_successes=tool_data.get("total_successes", 0),
                    total_failures=tool_data.get("total_failures", 0),
                    total_observations=tool_data.get("total_observations", 0),
                    last_updated=tool_data.get("last_updated", 0.0),
                    last_failure_reason=tool_data.get("last_failure_reason", ""),
                )
        except (json.JSONDecodeError, KeyError, TypeError):
            # Corrupted state — start fresh
            self.state = TrustState()