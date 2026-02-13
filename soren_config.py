#!/usr/bin/env python3
"""
soren_config.py — Configuration management for Soren.

Priority: CLI args > config.yaml > .env > defaults
"""

import os
import sys
import argparse
from pathlib import Path
from typing import Any, Dict, Optional
from dataclasses import dataclass, field

# Optional YAML support
try:
    import yaml
    YAML_AVAILABLE = True
except ImportError:
    YAML_AVAILABLE = False

from dotenv import load_dotenv

# Load .env early
load_dotenv()


# =============================================================================
# DEFAULTS
# =============================================================================

DEFAULTS = {
    # Model
    "model": "claude-sonnet-4-5-20250929",
    "max_tokens": 8096,

    # Paths
    "base_dir": os.path.dirname(os.path.abspath(__file__)),
    "conversations_dir": "conversations",
    "logs_dir": "logs",
    "trust_data_dir": "trust_data",

    # Trust system
    "trust_auto_approve_threshold": 0.85,
    "trust_initial_confidence": 0.0,
    "trust_ema_alpha": 0.3,
    "trust_decay_factor": 0.5,
    "trust_min_observations": 5,

    # Security
    "max_file_size_bytes": 10_000_000,  # 10MB
    "critical_files": [
        "soren_core.py", "soren_config.py", "soren_security.py",
        "soren_tools.py", "soren_trust.py", "soren_persistence.py",
        "soren_logging.py", "soren_engine6.py", ".env", "config.yaml",
    ],
    "blocked_directories": ["/etc", "/var", "/usr", "/bin", "/sbin", "/boot", "/proc", "/sys"],

    # Agent behavior
    "max_tool_iterations": 10,
    "retry_max_attempts": 3,
    "retry_initial_delay": 1.0,

    # CSS execution contract
    "css_low_confidence_threshold": 0.75,
    "css_medium_confidence_threshold": 0.45,
    "css_volatile_freshness_hours": 24,
    "policy_feedback_min_records": 5,

    # Tribunal weights and gates
    "tribunal_veto_risk_threshold": 0.85,
    "tribunal_escalation_risk_threshold": 0.60,
    "tribunal_escalation_confidence_threshold": 0.45,
    "tribunal_weight_safety": 0.24,
    "tribunal_weight_sovereignty": 0.22,
    "tribunal_weight_correctness": 0.20,
    "tribunal_weight_reversibility": 0.16,
    "tribunal_weight_resource_efficiency": 0.08,
    "tribunal_weight_strategic_fit": 0.10,

    # Engine 6
    "engine6_max_improvement_iterations": 3,
    "engine6_measurement_frequency": 5,  # every 5th feature

    # Logging
    "log_format": "both",  # "json", "human", or "both"
}


@dataclass
class SorenConfig:
    """Immutable configuration for a Soren session."""

    # Model
    model: str = DEFAULTS["model"]
    max_tokens: int = DEFAULTS["max_tokens"]
    api_key: str = ""

    # Paths
    base_dir: str = DEFAULTS["base_dir"]
    conversations_dir: str = DEFAULTS["conversations_dir"]
    logs_dir: str = DEFAULTS["logs_dir"]
    trust_data_dir: str = DEFAULTS["trust_data_dir"]
    system_prompt_path: str = ""

    # Trust
    trust_auto_approve_threshold: float = DEFAULTS["trust_auto_approve_threshold"]
    trust_initial_confidence: float = DEFAULTS["trust_initial_confidence"]
    trust_ema_alpha: float = DEFAULTS["trust_ema_alpha"]
    trust_decay_factor: float = DEFAULTS["trust_decay_factor"]
    trust_min_observations: int = DEFAULTS["trust_min_observations"]

    # Security
    max_file_size_bytes: int = DEFAULTS["max_file_size_bytes"]
    critical_files: list = field(default_factory=lambda: list(DEFAULTS["critical_files"]))
    blocked_directories: list = field(default_factory=lambda: list(DEFAULTS["blocked_directories"]))

    # Agent behavior
    max_tool_iterations: int = DEFAULTS["max_tool_iterations"]
    retry_max_attempts: int = DEFAULTS["retry_max_attempts"]
    retry_initial_delay: float = DEFAULTS["retry_initial_delay"]

    # CSS execution contract
    css_low_confidence_threshold: float = DEFAULTS["css_low_confidence_threshold"]
    css_medium_confidence_threshold: float = DEFAULTS["css_medium_confidence_threshold"]
    css_volatile_freshness_hours: int = DEFAULTS["css_volatile_freshness_hours"]
    policy_feedback_min_records: int = DEFAULTS["policy_feedback_min_records"]

    # Tribunal
    tribunal_veto_risk_threshold: float = DEFAULTS["tribunal_veto_risk_threshold"]
    tribunal_escalation_risk_threshold: float = DEFAULTS["tribunal_escalation_risk_threshold"]
    tribunal_escalation_confidence_threshold: float = DEFAULTS["tribunal_escalation_confidence_threshold"]
    tribunal_weight_safety: float = DEFAULTS["tribunal_weight_safety"]
    tribunal_weight_sovereignty: float = DEFAULTS["tribunal_weight_sovereignty"]
    tribunal_weight_correctness: float = DEFAULTS["tribunal_weight_correctness"]
    tribunal_weight_reversibility: float = DEFAULTS["tribunal_weight_reversibility"]
    tribunal_weight_resource_efficiency: float = DEFAULTS["tribunal_weight_resource_efficiency"]
    tribunal_weight_strategic_fit: float = DEFAULTS["tribunal_weight_strategic_fit"]

    # Engine 6
    engine6_max_improvement_iterations: int = DEFAULTS["engine6_max_improvement_iterations"]
    engine6_measurement_frequency: int = DEFAULTS["engine6_measurement_frequency"]

    # Logging
    log_format: str = DEFAULTS["log_format"]

    # CLI action flags
    action: str = "chat"  # "chat", "resume", "list", "search"
    resume_id: Optional[str] = None
    search_query: Optional[str] = None
    list_count: int = 10

    def __post_init__(self):
        """Resolve paths and validate."""
        if not self.system_prompt_path:
            self.system_prompt_path = os.path.join(self.base_dir, "soren_system_prompt_v01.txt")

        if not self.api_key:
            self.api_key = os.environ.get("ANTHROPIC_API_KEY", "")

        # Make relative paths absolute from base_dir
        for attr in ("conversations_dir", "logs_dir", "trust_data_dir"):
            path = getattr(self, attr)
            if not os.path.isabs(path):
                setattr(self, attr, os.path.join(self.base_dir, path))

    def validate(self) -> list:
        """Return list of validation errors. Empty = valid."""
        errors = []
        if not self.api_key:
            errors.append("No API key found. Set ANTHROPIC_API_KEY in .env or environment.")
        if not os.path.exists(self.system_prompt_path):
            errors.append(f"System prompt not found: {self.system_prompt_path}")
        if self.max_tokens < 1:
            errors.append(f"max_tokens must be positive, got {self.max_tokens}")
        if not (0.0 <= self.trust_auto_approve_threshold <= 1.0):
            errors.append(f"trust_auto_approve_threshold must be 0.0-1.0, got {self.trust_auto_approve_threshold}")
        if not (0.0 < self.trust_ema_alpha <= 1.0):
            errors.append(f"trust_ema_alpha must be (0.0, 1.0], got {self.trust_ema_alpha}")
        if not (0.0 < self.css_medium_confidence_threshold <= 1.0):
            errors.append(
                f"css_medium_confidence_threshold must be (0.0, 1.0], got {self.css_medium_confidence_threshold}"
            )
        if not (0.0 < self.css_low_confidence_threshold <= 1.0):
            errors.append(
                f"css_low_confidence_threshold must be (0.0, 1.0], got {self.css_low_confidence_threshold}"
            )
        if self.css_medium_confidence_threshold > self.css_low_confidence_threshold:
            errors.append(
                "css_medium_confidence_threshold must be <= css_low_confidence_threshold"
            )
        if self.css_volatile_freshness_hours < 1:
            errors.append(
                f"css_volatile_freshness_hours must be >= 1, got {self.css_volatile_freshness_hours}"
            )
        if self.policy_feedback_min_records < 3:
            errors.append(
                f"policy_feedback_min_records must be >= 3, got {self.policy_feedback_min_records}"
            )
        for field_name in (
            "tribunal_veto_risk_threshold",
            "tribunal_escalation_risk_threshold",
            "tribunal_escalation_confidence_threshold",
            "tribunal_weight_safety",
            "tribunal_weight_sovereignty",
            "tribunal_weight_correctness",
            "tribunal_weight_reversibility",
            "tribunal_weight_resource_efficiency",
            "tribunal_weight_strategic_fit",
        ):
            value = getattr(self, field_name)
            if not (0.0 <= value <= 1.0):
                errors.append(f"{field_name} must be 0.0-1.0, got {value}")
        weights_sum = (
            self.tribunal_weight_safety
            + self.tribunal_weight_sovereignty
            + self.tribunal_weight_correctness
            + self.tribunal_weight_reversibility
            + self.tribunal_weight_resource_efficiency
            + self.tribunal_weight_strategic_fit
        )
        if abs(weights_sum - 1.0) > 0.01:
            errors.append(
                f"tribunal weights must sum to ~1.0, got {weights_sum:.3f}"
            )
        return errors


def load_yaml_config(path: str) -> Dict[str, Any]:
    """Load configuration from YAML file. Returns empty dict on failure."""
    if not YAML_AVAILABLE:
        return {}
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r") as f:
            data = yaml.safe_load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def parse_cli_args(argv: Optional[list] = None) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        prog="soren",
        description="Soren — Sovereignty-Oriented Reasoning Engine for Navigation",
    )

    # Actions
    action_group = parser.add_mutually_exclusive_group()
    action_group.add_argument(
        "--resume", nargs="?", const="latest", default=None, metavar="SESSION_ID",
        help="Resume a conversation. Use without argument for latest, or specify session ID."
    )
    action_group.add_argument(
        "--list", nargs="?", const=10, type=int, default=None, metavar="COUNT",
        help="List recent conversations (default: 10)"
    )
    action_group.add_argument(
        "--search", type=str, default=None, metavar="QUERY",
        help="Search conversations by content"
    )

    # Configuration overrides
    parser.add_argument("--model", type=str, help="Model to use")
    parser.add_argument("--max-tokens", type=int, help="Max tokens per response")
    parser.add_argument("--config", type=str, default=None, help="Path to config.yaml")
    parser.add_argument("--max-iterations", type=int, help="Max tool iterations per turn")
    parser.add_argument("--trust-threshold", type=float, help="Auto-approve trust threshold")
    parser.add_argument("--log-format", choices=["json", "human", "both"], help="Log format")

    return parser.parse_args(argv)


def build_config(argv: Optional[list] = None) -> SorenConfig:
    """
    Build configuration with priority: CLI > config.yaml > .env > defaults.

    Args:
        argv: Command-line arguments (None = sys.argv)

    Returns:
        Fully resolved SorenConfig
    """
    args = parse_cli_args(argv)

    # Start with defaults
    config_dict = dict(DEFAULTS)

    # Layer 2: config.yaml
    yaml_path = args.config or os.path.join(DEFAULTS["base_dir"], "config.yaml")
    yaml_config = load_yaml_config(yaml_path)
    for key, value in yaml_config.items():
        if key in config_dict:
            config_dict[key] = value

    # Layer 3: CLI overrides
    if args.model:
        config_dict["model"] = args.model
    if args.max_tokens:
        config_dict["max_tokens"] = args.max_tokens
    if args.max_iterations:
        config_dict["max_tool_iterations"] = args.max_iterations
    if args.trust_threshold is not None:
        config_dict["trust_auto_approve_threshold"] = args.trust_threshold
    if args.log_format:
        config_dict["log_format"] = args.log_format

    # Determine action
    action = "chat"
    resume_id = None
    search_query = None
    list_count = 10

    if args.resume is not None:
        action = "resume"
        resume_id = args.resume if args.resume != "latest" else None
    elif args.list is not None:
        action = "list"
        list_count = args.list
    elif args.search is not None:
        action = "search"
        search_query = args.search

    # Build config object
    config = SorenConfig(
        model=config_dict["model"],
        max_tokens=config_dict["max_tokens"],
        base_dir=config_dict["base_dir"],
        conversations_dir=config_dict["conversations_dir"],
        logs_dir=config_dict["logs_dir"],
        trust_data_dir=config_dict["trust_data_dir"],
        trust_auto_approve_threshold=config_dict["trust_auto_approve_threshold"],
        trust_initial_confidence=config_dict["trust_initial_confidence"],
        trust_ema_alpha=config_dict["trust_ema_alpha"],
        trust_decay_factor=config_dict["trust_decay_factor"],
        trust_min_observations=config_dict["trust_min_observations"],
        max_file_size_bytes=config_dict["max_file_size_bytes"],
        critical_files=config_dict["critical_files"],
        blocked_directories=config_dict["blocked_directories"],
        max_tool_iterations=config_dict["max_tool_iterations"],
        retry_max_attempts=config_dict["retry_max_attempts"],
        retry_initial_delay=config_dict["retry_initial_delay"],
        css_low_confidence_threshold=config_dict["css_low_confidence_threshold"],
        css_medium_confidence_threshold=config_dict["css_medium_confidence_threshold"],
        css_volatile_freshness_hours=config_dict["css_volatile_freshness_hours"],
        policy_feedback_min_records=config_dict["policy_feedback_min_records"],
        tribunal_veto_risk_threshold=config_dict["tribunal_veto_risk_threshold"],
        tribunal_escalation_risk_threshold=config_dict["tribunal_escalation_risk_threshold"],
        tribunal_escalation_confidence_threshold=config_dict["tribunal_escalation_confidence_threshold"],
        tribunal_weight_safety=config_dict["tribunal_weight_safety"],
        tribunal_weight_sovereignty=config_dict["tribunal_weight_sovereignty"],
        tribunal_weight_correctness=config_dict["tribunal_weight_correctness"],
        tribunal_weight_reversibility=config_dict["tribunal_weight_reversibility"],
        tribunal_weight_resource_efficiency=config_dict["tribunal_weight_resource_efficiency"],
        tribunal_weight_strategic_fit=config_dict["tribunal_weight_strategic_fit"],
        engine6_max_improvement_iterations=config_dict["engine6_max_improvement_iterations"],
        engine6_measurement_frequency=config_dict["engine6_measurement_frequency"],
        log_format=config_dict["log_format"],
        action=action,
        resume_id=resume_id,
        search_query=search_query,
        list_count=list_count,
    )

    return config
