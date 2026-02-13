#!/usr/bin/env python3
"""
soren_engine6.py — Engine 6: Self-Improvement System (MVP).

5-step process:
  Step 1: Complete Implementation (normal Soren/Sonnet execution)
  Step 2: Structured Gap Analysis (multiple specific prompts)
  Step 3: Human Review (severity ratings, user selects improvements)
  Step 4: Implementation (execute selected improvements, max iterations)
  Step 5: Measurement (periodic Opus calibration)

This module provides the gap analysis prompts, severity rating system,
and measurement tracking. The actual execution happens in soren_core.py.
"""

import json
import os
import time
from dataclasses import dataclass, field, asdict
from datetime import datetime
from typing import Any, Dict, List, Optional

from soren_config import SorenConfig


# =============================================================================
# SEVERITY RATING
# =============================================================================

SEVERITY_LEVELS = {
    1: "⭐",
    2: "⭐⭐",
    3: "⭐⭐⭐",
    4: "⭐⭐⭐⭐",
    5: "⭐⭐⭐⭐⭐",
}

SEVERITY_LABELS = {
    1: "Minor — cosmetic or style improvement",
    2: "Low — nice to have, no functional impact",
    3: "Medium — improves reliability or maintainability",
    4: "High — affects correctness or security",
    5: "Critical — will cause failures or data loss",
}


@dataclass
class GapFinding:
    """A single finding from gap analysis."""
    category: str  # "error_handling", "security", "architecture", "performance", "assumptions"
    description: str
    severity: int  # 1-5
    recommendation: str
    effort: str  # "trivial", "small", "medium", "large"
    selected: bool = False  # Whether user selected this for implementation


@dataclass
class GapAnalysisResult:
    """Complete result of a gap analysis pass."""
    findings: List[GapFinding] = field(default_factory=list)
    analysis_timestamp: str = ""
    analysis_duration_ms: float = 0.0
    prompt_used: str = ""

    def __post_init__(self):
        if not self.analysis_timestamp:
            self.analysis_timestamp = datetime.now().isoformat()


@dataclass
class MeasurementRecord:
    """Record of an Engine 6 measurement (Opus comparison)."""
    feature_name: str
    timestamp: str = ""
    sonnet_findings_count: int = 0
    opus_findings_count: int = 0
    overlap_count: int = 0
    sonnet_only_count: int = 0
    opus_only_count: int = 0
    accuracy_score: float = 0.0  # overlap / opus_total
    blind_spots: List[str] = field(default_factory=list)
    cost_sonnet: float = 0.0
    cost_opus: float = 0.0

    def __post_init__(self):
        if not self.timestamp:
            self.timestamp = datetime.now().isoformat()


# =============================================================================
# GAP ANALYSIS PROMPTS
# =============================================================================

GAP_ANALYSIS_PROMPTS = {
    "error_handling": {
        "prompt": (
            "Review the following code/output for error handling gaps. "
            "For each gap found, specify:\n"
            "1. What error condition is unhandled\n"
            "2. What would happen if it occurs\n"
            "3. How to fix it\n"
            "4. Severity (1-5)\n\n"
            "Focus on: missing try/catch, silent failures, error messages that "
            "lose context, retry logic gaps, resource cleanup on failure."
        ),
        "category": "error_handling",
    },
    "security": {
        "prompt": (
            "Review the following for security implications in a single-user "
            "local AI agent context. Focus on:\n"
            "1. Could the LLM be tricked into dangerous operations?\n"
            "2. Are there accidental data loss scenarios?\n"
            "3. Could prompt injection cause unwanted file operations?\n"
            "4. Are there input validation gaps?\n\n"
            "Do NOT flag enterprise security concerns (TOCTOU, concurrent access, etc.) "
            "— this is a single-user local tool."
        ),
        "category": "security",
    },
    "assumptions": {
        "prompt": (
            "Identify fragile assumptions in the following code/output:\n"
            "1. What assumptions are made about input format?\n"
            "2. What assumptions are made about environment?\n"
            "3. What assumptions are made about API behavior?\n"
            "4. Which assumptions would break at 10x scale?\n"
            "5. Which assumptions are undocumented?\n\n"
            "For each, rate severity (1-5) and suggest how to make it robust."
        ),
        "category": "assumptions",
    },
    "performance": {
        "prompt": (
            "Analyze the following for performance concerns:\n"
            "1. Are there O(n²) or worse operations that could be O(n)?\n"
            "2. Are there unnecessary API calls or file I/O?\n"
            "3. Is there unnecessary memory usage?\n"
            "4. Are there blocking operations that could be async?\n\n"
            "Only flag issues that would matter in practice for this use case "
            "(interactive AI agent with human-speed interaction)."
        ),
        "category": "performance",
    },
    "architecture": {
        "prompt": (
            "Review the following for architectural concerns:\n"
            "1. Is the problem framed correctly?\n"
            "2. Are responsibilities clearly separated?\n"
            "3. Are there circular dependencies?\n"
            "4. Is the abstraction level appropriate (not over/under-engineered)?\n"
            "5. Would this design support the next 3 likely features?\n\n"
            "Be specific about what to change and why."
        ),
        "category": "architecture",
    },
}


# =============================================================================
# BLIND SPOT TAXONOMY
# =============================================================================

@dataclass
class BlindSpotEntry:
    """A recorded blind spot category."""
    category: str
    description: str
    examples: List[str] = field(default_factory=list)
    frequency: int = 0  # How many times this blind spot has been observed
    last_seen: str = ""


class BlindSpotTracker:
    """Tracks categories that Sonnet systematically misses."""

    # Initial taxonomy based on known patterns
    INITIAL_TAXONOMY = {
        "context_loss": BlindSpotEntry(
            category="context_loss",
            description="Failing to maintain conversation context across tool calls",
            examples=["Tool use messages not appended to conversation history"],
        ),
        "variable_initialization": BlindSpotEntry(
            category="variable_initialization",
            description="Using variables before they are initialized",
            examples=["delay variable in retry_with_backoff"],
        ),
        "parameter_naming": BlindSpotEntry(
            category="parameter_naming",
            description="Inconsistent parameter names between function signature and usage",
            examples=["metadata vs session_metadata in save_conversation"],
        ),
        "threat_model_mismatch": BlindSpotEntry(
            category="threat_model_mismatch",
            description="Security measures that don't match the actual threat model",
            examples=["TOCTOU protection in single-threaded agent"],
        ),
        "circular_validation": BlindSpotEntry(
            category="circular_validation",
            description="Validation that confirms its own assumptions",
            examples=["Self-assessment of quality without external measurement"],
        ),
    }

    def __init__(self, config: SorenConfig):
        self.config = config
        self._persistence_path = os.path.join(
            config.trust_data_dir, "blind_spots.json"
        )
        self.entries: Dict[str, BlindSpotEntry] = dict(self.INITIAL_TAXONOMY)
        self._load()

    def record(self, category: str, description: str, example: str = ""):
        """Record a blind spot observation."""
        if category not in self.entries:
            self.entries[category] = BlindSpotEntry(
                category=category,
                description=description,
            )

        entry = self.entries[category]
        entry.frequency += 1
        entry.last_seen = datetime.now().isoformat()
        if example and example not in entry.examples:
            entry.examples.append(example)

        self._save()

    def get_summary(self) -> List[Dict[str, Any]]:
        """Get blind spot summary sorted by frequency."""
        return sorted(
            [
                {
                    "category": e.category,
                    "description": e.description,
                    "frequency": e.frequency,
                    "examples": e.examples[:3],  # Top 3 examples
                    "last_seen": e.last_seen,
                }
                for e in self.entries.values()
            ],
            key=lambda x: x["frequency"],
            reverse=True,
        )

    def _save(self):
        """Persist blind spots to disk."""
        try:
            os.makedirs(os.path.dirname(self._persistence_path), exist_ok=True)
            data = {
                name: asdict(entry) for name, entry in self.entries.items()
            }
            tmp = self._persistence_path + ".tmp"
            with open(tmp, "w") as f:
                json.dump(data, f, indent=2)
            os.replace(tmp, self._persistence_path)
        except Exception:
            pass

    def _load(self):
        """Load blind spots from disk."""
        if not os.path.exists(self._persistence_path):
            return
        try:
            with open(self._persistence_path, "r") as f:
                data = json.load(f)
            for name, entry_data in data.items():
                self.entries[name] = BlindSpotEntry(**entry_data)
        except (json.JSONDecodeError, TypeError):
            pass


# =============================================================================
# ENGINE 6 CONTROLLER
# =============================================================================

class Engine6:
    """
    Engine 6 self-improvement controller.

    Manages the 5-step improvement process:
      1. Implementation (handled by soren_core)
      2. Gap Analysis (structured prompts)
      3. Human Review (severity + selection)
      4. Implementation of improvements (max iterations)
      5. Measurement (periodic Opus comparison)
    """

    def __init__(self, config: SorenConfig):
        self.config = config
        self.blind_spots = BlindSpotTracker(config)
        self.max_iterations = config.engine6_max_improvement_iterations
        self.measurement_frequency = config.engine6_measurement_frequency

        # Tracking
        self._measurements_path = os.path.join(
            config.trust_data_dir, "engine6_measurements.json"
        )
        self._feature_count = 0
        self.measurements: List[MeasurementRecord] = []
        self._load_measurements()

    def get_gap_analysis_prompts(self, context: str = "") -> Dict[str, str]:
        """
        Get the structured gap analysis prompts with context prepended.

        Args:
            context: The code/output to analyze

        Returns:
            Dict of prompt_name -> full_prompt
        """
        prompts = {}
        for name, config in GAP_ANALYSIS_PROMPTS.items():
            full_prompt = config["prompt"]
            if context:
                full_prompt = f"Context:\n```\n{context}\n```\n\n{full_prompt}"
            prompts[name] = full_prompt
        return prompts

    def format_findings_for_review(self, findings: List[GapFinding]) -> str:
        """
        Format findings for human review with severity ratings.

        Returns:
            Formatted string for terminal display
        """
        if not findings:
            return "No findings from gap analysis."

        # Sort by severity (highest first)
        sorted_findings = sorted(findings, key=lambda f: f.severity, reverse=True)

        lines = [
            "=" * 70,
            "ENGINE 6 — GAP ANALYSIS FINDINGS",
            "=" * 70,
            "",
        ]

        for i, finding in enumerate(sorted_findings, 1):
            stars = SEVERITY_LEVELS.get(finding.severity, "?")
            label = SEVERITY_LABELS.get(finding.severity, "Unknown")

            lines.extend([
                f"  [{i}] {stars} ({label})",
                f"      Category: {finding.category}",
                f"      Issue: {finding.description}",
                f"      Fix: {finding.recommendation}",
                f"      Effort: {finding.effort}",
                "",
            ])

        lines.extend([
            "=" * 70,
            "Enter numbers to implement (comma-separated), 'all', or 'none':",
        ])

        return "\n".join(lines)

    def select_findings(
        self, findings: List[GapFinding], selection: str
    ) -> List[GapFinding]:
        """
        Process user selection of findings to implement.

        Args:
            findings: All findings from gap analysis
            selection: User input ("all", "none", "1,3,5", etc.)

        Returns:
            List of selected findings
        """
        sorted_findings = sorted(findings, key=lambda f: f.severity, reverse=True)

        selection = selection.strip().lower()
        if selection == "none":
            return []
        if selection == "all":
            for f in sorted_findings:
                f.selected = True
            return sorted_findings

        try:
            indices = [int(x.strip()) - 1 for x in selection.split(",")]
            selected = []
            for idx in indices:
                if 0 <= idx < len(sorted_findings):
                    sorted_findings[idx].selected = True
                    selected.append(sorted_findings[idx])
            return selected
        except ValueError:
            return []

    def should_measure(self) -> bool:
        """Check if it's time for an Opus measurement pass."""
        self._feature_count += 1
        return self._feature_count % self.measurement_frequency == 0

    def record_measurement(self, record: MeasurementRecord):
        """Record a measurement result."""
        self.measurements.append(record)
        self._save_measurements()

    def get_measurement_summary(self) -> Dict[str, Any]:
        """Get summary of all measurements."""
        if not self.measurements:
            return {"total_measurements": 0, "average_accuracy": 0.0}

        accuracies = [m.accuracy_score for m in self.measurements]
        all_blind_spots = []
        for m in self.measurements:
            all_blind_spots.extend(m.blind_spots)

        return {
            "total_measurements": len(self.measurements),
            "average_accuracy": sum(accuracies) / len(accuracies),
            "min_accuracy": min(accuracies),
            "max_accuracy": max(accuracies),
            "total_blind_spots_found": len(all_blind_spots),
            "unique_blind_spot_categories": len(set(all_blind_spots)),
        }

    def _save_measurements(self):
        """Persist measurements to disk."""
        try:
            os.makedirs(os.path.dirname(self._measurements_path), exist_ok=True)
            data = [asdict(m) for m in self.measurements]
            tmp = self._measurements_path + ".tmp"
            with open(tmp, "w") as f:
                json.dump(data, f, indent=2)
            os.replace(tmp, self._measurements_path)
        except Exception:
            pass

    def _load_measurements(self):
        """Load measurements from disk."""
        if not os.path.exists(self._measurements_path):
            return
        try:
            with open(self._measurements_path, "r") as f:
                data = json.load(f)
            self.measurements = [MeasurementRecord(**m) for m in data]
        except (json.JSONDecodeError, TypeError):
            pass