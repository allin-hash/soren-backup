#!/usr/bin/env python3
"""
soren_policy_feedback.py — Bounded policy feedback loop.

Implements controlled policy evolution:
  observe -> classify -> propose bounded patch -> (optional) apply
All changes are parameter-level, auditable, and revertible.
"""

import json
import os
from dataclasses import dataclass, asdict
from datetime import datetime
from typing import Dict, List, Optional


@dataclass(frozen=True)
class ExecutionRecord:
    task_id: str
    success: bool
    governor_override: bool
    uncertainty_band: str
    failure_class: Optional[str] = None
    domain: str = "operational"
    timestamp: str = ""


@dataclass(frozen=True)
class PolicyPatchProposal:
    proposal_id: str
    created_at: str
    current_version: int
    changes: Dict[str, float]
    rationale: List[str]
    predicted_impact: str
    risk: str
    rollback_trigger: str
    requires_governor_approval: bool = True


class PolicyFeedbackLoop:
    """Produces bounded policy patch proposals from execution history."""

    def __init__(self, config):
        self.config = config
        self.state_path = os.path.join(config.trust_data_dir, "policy_state.json")
        self.proposals_path = os.path.join(config.trust_data_dir, "policy_proposals.jsonl")
        self.records_path = os.path.join(config.trust_data_dir, "policy_records.jsonl")
        self._state = self._load_state()
        self.min_records = int(getattr(config, "policy_feedback_min_records", 5))
        self.bounds = {
            "css_low_confidence_threshold": (0.55, 0.95),
            "css_medium_confidence_threshold": (0.25, 0.80),
            "css_volatile_freshness_hours": (1.0, 168.0),
        }

    def _load_state(self) -> Dict[str, object]:
        if not os.path.exists(self.state_path):
            return {
                "version": 1,
                "active": {
                    "css_low_confidence_threshold": getattr(self.config, "css_low_confidence_threshold", 0.75),
                    "css_medium_confidence_threshold": getattr(self.config, "css_medium_confidence_threshold", 0.45),
                    "css_volatile_freshness_hours": float(getattr(self.config, "css_volatile_freshness_hours", 24)),
                },
                "history": [],
            }
        try:
            with open(self.state_path, "r") as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError):
            return {
                "version": 1,
                "active": {
                    "css_low_confidence_threshold": getattr(self.config, "css_low_confidence_threshold", 0.75),
                    "css_medium_confidence_threshold": getattr(self.config, "css_medium_confidence_threshold", 0.45),
                    "css_volatile_freshness_hours": float(getattr(self.config, "css_volatile_freshness_hours", 24)),
                },
                "history": [],
            }

    def _save_state(self):
        os.makedirs(os.path.dirname(self.state_path), exist_ok=True)
        tmp = self.state_path + ".tmp"
        with open(tmp, "w") as f:
            json.dump(self._state, f, indent=2)
        os.replace(tmp, self.state_path)

    def current_policy(self) -> Dict[str, float]:
        return dict(self._state["active"])

    def propose_patch(self, records: List[ExecutionRecord]) -> Optional[PolicyPatchProposal]:
        if len(records) < self.min_records:
            return None

        total = len(records)
        overrides = sum(1 for r in records if r.governor_override)
        failures = sum(1 for r in records if not r.success)
        stale_failures = sum(1 for r in records if (r.failure_class or "") == "stale_assumption")
        timeout_failures = sum(1 for r in records if (r.failure_class or "") == "timeout")

        override_rate = overrides / total
        failure_rate = failures / total
        stale_rate = stale_failures / total
        timeout_rate = timeout_failures / total

        active = self.current_policy()
        changes: Dict[str, float] = {}
        rationale: List[str] = []

        if override_rate > 0.30:
            changes["css_low_confidence_threshold"] = self._clamp(
                "css_low_confidence_threshold", active["css_low_confidence_threshold"] + 0.05
            )
            changes["css_medium_confidence_threshold"] = self._clamp(
                "css_medium_confidence_threshold", active["css_medium_confidence_threshold"] + 0.05
            )
            rationale.append(f"Governor override rate {override_rate:.2%} is high; tighten autonomy thresholds.")
        elif failure_rate < 0.10 and override_rate < 0.10:
            changes["css_low_confidence_threshold"] = self._clamp(
                "css_low_confidence_threshold", active["css_low_confidence_threshold"] - 0.02
            )
            rationale.append("Low failure/override rates; modestly relax high-threshold friction.")

        if stale_rate > 0.10:
            changes["css_volatile_freshness_hours"] = self._clamp(
                "css_volatile_freshness_hours", active["css_volatile_freshness_hours"] - 6.0
            )
            rationale.append("Stale assumption failures elevated; require fresher volatile-domain checks.")

        if timeout_rate > 0.15:
            # Stricter medium threshold to route more work into explicit confirmation/halt paths.
            changes["css_medium_confidence_threshold"] = self._clamp(
                "css_medium_confidence_threshold",
                max(changes.get("css_medium_confidence_threshold", active["css_medium_confidence_threshold"]),
                    active["css_medium_confidence_threshold"] + 0.03),
            )
            rationale.append("Timeout failures elevated; route marginal-confidence actions more conservatively.")

        # No meaningful change.
        if not changes:
            return None

        proposal = PolicyPatchProposal(
            proposal_id=f"policy_{datetime.now().strftime('%Y%m%d_%H%M%S')}",
            created_at=datetime.now().isoformat(),
            current_version=int(self._state["version"]),
            changes=changes,
            rationale=rationale,
            predicted_impact=(
                "Fewer unapproved/risky actions at the cost of slightly more confirmations."
            ),
            risk="low_to_medium",
            rollback_trigger=(
                "Auto-revert if override_rate or failure_rate worsens by >=10% in next 20 records."
            ),
        )
        self._append_proposal(proposal)
        return proposal

    def record_execution(self, record: ExecutionRecord):
        os.makedirs(os.path.dirname(self.records_path), exist_ok=True)
        with open(self.records_path, "a") as f:
            f.write(json.dumps(asdict(record)) + "\n")

    def propose_from_recent_records(self) -> Optional[PolicyPatchProposal]:
        records = self._load_recent_records(self.min_records)
        if len(records) < self.min_records:
            return None
        return self.propose_patch(records)

    def apply_patch(self, proposal: PolicyPatchProposal, approved: bool) -> bool:
        if not approved:
            return False

        active = self.current_policy()
        prior = dict(active)
        for key, value in proposal.changes.items():
            if key in self.bounds:
                active[key] = self._clamp(key, float(value))

        # Keep medium <= low invariant.
        if active["css_medium_confidence_threshold"] > active["css_low_confidence_threshold"]:
            active["css_medium_confidence_threshold"] = active["css_low_confidence_threshold"]

        self._state["active"] = active
        self._state["version"] = int(self._state["version"]) + 1
        self._state["history"].append({
            "proposal_id": proposal.proposal_id,
            "applied_at": datetime.now().isoformat(),
            "before": prior,
            "after": active,
        })
        self._save_state()
        return True

    def _append_proposal(self, proposal: PolicyPatchProposal):
        os.makedirs(os.path.dirname(self.proposals_path), exist_ok=True)
        with open(self.proposals_path, "a") as f:
            f.write(json.dumps(asdict(proposal)) + "\n")

    def _load_recent_records(self, max_records: int) -> List[ExecutionRecord]:
        if not os.path.exists(self.records_path):
            return []
        try:
            with open(self.records_path, "r") as f:
                lines = f.readlines()[-max_records:]
            records: List[ExecutionRecord] = []
            for line in lines:
                data = json.loads(line)
                records.append(ExecutionRecord(**data))
            return records
        except (OSError, json.JSONDecodeError, TypeError):
            return []

    def _clamp(self, key: str, value: float) -> float:
        lo, hi = self.bounds[key]
        return max(lo, min(hi, value))
