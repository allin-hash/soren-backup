#!/usr/bin/env python3
"""
soren_css.py — CSS execution contract and policy controls.

Turns CSS from high-level guidance into enforceable runtime policy:
  - Decision-rights binding (who can authorize what)
  - Uncertainty routing (proceed / confirm / halt)
  - Evidence contracts by claim type
  - Failure taxonomy classification
  - Temporal freshness checks for volatile domains
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from typing import Dict, Iterable, List, Optional, Tuple


class ClaimType(Enum):
    OPERATIONAL = "operational"
    ANALYTICAL = "analytical"
    SECURITY = "security"
    CREATIVE = "creative"


class UncertaintyBand(Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class ActionBand(Enum):
    PROCEED = "proceed"
    REQUIRE_CONFIRMATION = "require_confirmation"
    HALT = "halt"


class FailureClass(Enum):
    LOGIC_ERROR = "logic_error"
    BOUNDARY_ERROR = "boundary_error"
    MISSING_DEPENDENCY = "missing_dependency"
    STALE_ASSUMPTION = "stale_assumption"
    PERMISSION_DENIED = "permission_denied"
    TIMEOUT = "timeout"
    EXTERNAL_API_ERROR = "external_api_error"
    VERIFICATION_FAILURE = "verification_failure"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class EvidenceContract:
    claim_type: ClaimType
    min_artifacts: int
    requires_observable_output: bool


@dataclass(frozen=True)
class CSSDecision:
    action_band: ActionBand
    requires_governor_approval: bool
    reason: str


class CSSPolicyEngine:
    """Runtime CSS contract evaluator."""

    def __init__(self, config):
        self.config = config
        self.low_confidence_threshold = getattr(config, "css_low_confidence_threshold", 0.75)
        self.medium_confidence_threshold = getattr(config, "css_medium_confidence_threshold", 0.45)
        self.volatile_max_age_hours = getattr(config, "css_volatile_freshness_hours", 24)
        self.volatile_domains = {
            "market", "finance", "news", "security", "api", "framework", "javascript", "npm",
        }
        self.irreversible_tools = {"delete_file", "shell_command"}
        self.evidence_contracts: Dict[ClaimType, EvidenceContract] = {
            ClaimType.OPERATIONAL: EvidenceContract(
                claim_type=ClaimType.OPERATIONAL,
                min_artifacts=1,
                requires_observable_output=True,
            ),
            ClaimType.ANALYTICAL: EvidenceContract(
                claim_type=ClaimType.ANALYTICAL,
                min_artifacts=1,
                requires_observable_output=False,
            ),
            ClaimType.SECURITY: EvidenceContract(
                claim_type=ClaimType.SECURITY,
                min_artifacts=2,
                requires_observable_output=True,
            ),
            ClaimType.CREATIVE: EvidenceContract(
                claim_type=ClaimType.CREATIVE,
                min_artifacts=0,
                requires_observable_output=False,
            ),
        }

    def confidence_to_uncertainty(self, confidence: float) -> UncertaintyBand:
        """Map numeric confidence to uncertainty band."""
        if confidence >= self.low_confidence_threshold:
            return UncertaintyBand.LOW
        if confidence >= self.medium_confidence_threshold:
            return UncertaintyBand.MEDIUM
        return UncertaintyBand.HIGH

    def route_uncertainty(self, band: UncertaintyBand, consequential: bool) -> ActionBand:
        """
        Route action by uncertainty:
          low -> proceed (or confirm if consequential)
          medium -> confirmation
          high -> halt
        """
        if band == UncertaintyBand.HIGH:
            return ActionBand.HALT
        if band == UncertaintyBand.MEDIUM:
            return ActionBand.REQUIRE_CONFIRMATION
        if consequential:
            return ActionBand.REQUIRE_CONFIRMATION
        return ActionBand.PROCEED

    def evaluate_tool_operation(
        self,
        tool_name: str,
        uncertainty_band: UncertaintyBand = UncertaintyBand.MEDIUM,
    ) -> CSSDecision:
        """Decision-rights and uncertainty routing for tool operations."""
        consequential = tool_name in self.irreversible_tools
        action = self.route_uncertainty(uncertainty_band, consequential=consequential)
        requires_governor = consequential or action in (ActionBand.REQUIRE_CONFIRMATION, ActionBand.HALT)
        if consequential:
            reason = f"{tool_name} is irreversible/high-impact and requires Governor authority"
        else:
            reason = f"Uncertainty routing decided '{action.value}'"
        return CSSDecision(
            action_band=action,
            requires_governor_approval=requires_governor,
            reason=reason,
        )

    def validate_evidence(
        self,
        claim_type: ClaimType,
        artifacts: Iterable[str],
    ) -> Tuple[bool, List[str]]:
        """Validate evidence against contract for the claim type."""
        contract = self.evidence_contracts.get(claim_type, self.evidence_contracts[ClaimType.OPERATIONAL])
        artifact_list = [a for a in artifacts if a and str(a).strip()]
        missing: List[str] = []

        if len(artifact_list) < contract.min_artifacts:
            missing.append(
                f"Need at least {contract.min_artifacts} evidence artifacts, got {len(artifact_list)}"
            )

        if contract.requires_observable_output:
            has_observable = any(
                ("success" in a.lower()) or ("result" in a.lower()) or ("exit_code" in a.lower())
                for a in artifact_list
            )
            if not has_observable:
                missing.append("Missing observable output artifact")

        return len(missing) == 0, missing

    def classify_failure(self, error_text: str) -> FailureClass:
        """Classify failure into a canonical taxonomy."""
        text = (error_text or "").lower()
        if "permission denied" in text:
            return FailureClass.PERMISSION_DENIED
        if "timeout" in text or "timed out" in text:
            return FailureClass.TIMEOUT
        if "not found" in text or "missing" in text:
            return FailureClass.MISSING_DEPENDENCY
        if "outside project directory" in text or "blocked" in text:
            return FailureClass.BOUNDARY_ERROR
        if "api error" in text or "rate limit" in text or "server error" in text:
            return FailureClass.EXTERNAL_API_ERROR
        if "verification failed" in text:
            return FailureClass.VERIFICATION_FAILURE
        if "assumption" in text or "stale" in text:
            return FailureClass.STALE_ASSUMPTION
        if "invalid" in text or "typeerror" in text or "valueerror" in text:
            return FailureClass.LOGIC_ERROR
        return FailureClass.UNKNOWN

    def requires_freshness_check(
        self,
        domain: str,
        last_verified_at_iso: Optional[str],
    ) -> bool:
        """Check whether prior knowledge is stale for volatile domains."""
        if not domain:
            return False

        domain_lower = domain.lower()
        if not any(token in domain_lower for token in self.volatile_domains):
            return False

        if not last_verified_at_iso:
            return True

        try:
            last_verified = datetime.fromisoformat(last_verified_at_iso)
        except ValueError:
            return True

        max_age = timedelta(hours=self.volatile_max_age_hours)
        return datetime.now() - last_verified > max_age
