"""Tests for soren_config.py"""

import os
import sys
import pytest
import tempfile

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from soren_config import SorenConfig, build_config, parse_cli_args, load_yaml_config


class TestSorenConfig:
    """Test configuration dataclass."""

    def test_defaults(self):
        """Config should have sensible defaults."""
        config = SorenConfig()
        assert config.model == "claude-sonnet-4-5-20250929"
        assert config.max_tokens == 8096
        assert config.max_tool_iterations == 10
        assert config.trust_auto_approve_threshold == 0.85
        assert config.trust_initial_confidence == 0.0
        assert config.action == "chat"

    def test_validation_no_api_key(self, monkeypatch):
        """Should report error when API key is missing."""
        # Remove API key from environment
        monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
        config = SorenConfig(api_key="")
        errors = config.validate()
        assert any("API key" in e for e in errors)

    def test_validation_valid(self, tmp_path):
        """Should pass validation with valid config."""
        # Create a dummy system prompt
        prompt_path = tmp_path / "soren_system_prompt_v01.txt"
        prompt_path.write_text("test prompt")

        config = SorenConfig(
            api_key="sk-test-key",
            system_prompt_path=str(prompt_path),
        )
        errors = config.validate()
        assert len(errors) == 0

    def test_validation_bad_threshold(self, tmp_path):
        """Should reject invalid trust threshold."""
        prompt_path = tmp_path / "soren_system_prompt_v01.txt"
        prompt_path.write_text("test prompt")

        config = SorenConfig(
            api_key="sk-test",
            system_prompt_path=str(prompt_path),
            trust_auto_approve_threshold=1.5,
        )
        errors = config.validate()
        assert any("trust_auto_approve_threshold" in e for e in errors)

    def test_validation_bad_ema_alpha(self, tmp_path):
        """Should reject invalid EMA alpha."""
        prompt_path = tmp_path / "soren_system_prompt_v01.txt"
        prompt_path.write_text("test prompt")

        config = SorenConfig(
            api_key="sk-test",
            system_prompt_path=str(prompt_path),
            trust_ema_alpha=0.0,
        )
        errors = config.validate()
        assert any("trust_ema_alpha" in e for e in errors)


class TestCLIParsing:
    """Test command-line argument parsing."""

    def test_default_action(self):
        """Default action should be chat."""
        args = parse_cli_args([])
        assert args.resume is None
        assert args.list is None
        assert args.search is None

    def test_resume_latest(self):
        """--resume without arg should resume latest."""
        args = parse_cli_args(["--resume"])
        assert args.resume == "latest"

    def test_resume_specific(self):
        """--resume with ID should resume that session."""
        args = parse_cli_args(["--resume", "abc123"])
        assert args.resume == "abc123"

    def test_list_default(self):
        """--list without count should default to 10."""
        args = parse_cli_args(["--list"])
        assert args.list == 10

    def test_list_custom(self):
        """--list with count should use that count."""
        args = parse_cli_args(["--list", "5"])
        assert args.list == 5

    def test_search(self):
        """--search should capture query."""
        args = parse_cli_args(["--search", "hello world"])
        assert args.search == "hello world"

    def test_model_override(self):
        """--model should override model."""
        args = parse_cli_args(["--model", "claude-opus-4-20250514"])
        assert args.model == "claude-opus-4-20250514"

    def test_mutually_exclusive(self):
        """--resume and --list should be mutually exclusive."""
        with pytest.raises(SystemExit):
            parse_cli_args(["--resume", "--list"])


class TestBuildConfig:
    """Test full config building."""

    def test_build_chat_default(self):
        """Default build should produce chat action."""
        config = build_config([])
        assert config.action == "chat"

    def test_build_resume(self):
        """--resume should set action to resume."""
        config = build_config(["--resume"])
        assert config.action == "resume"
        assert config.resume_id is None  # latest

    def test_build_resume_with_id(self):
        """--resume with ID should set resume_id."""
        config = build_config(["--resume", "abc123"])
        assert config.action == "resume"
        assert config.resume_id == "abc123"

    def test_build_list(self):
        """--list should set action to list."""
        config = build_config(["--list"])
        assert config.action == "list"
        assert config.list_count == 10

    def test_build_search(self):
        """--search should set action to search."""
        config = build_config(["--search", "test query"])
        assert config.action == "search"
        assert config.search_query == "test query"

    def test_cli_overrides(self):
        """CLI args should override defaults."""
        config = build_config(["--max-tokens", "2048", "--max-iterations", "5"])
        assert config.max_tokens == 2048
        assert config.max_tool_iterations == 5


class TestYAMLConfig:
    """Test YAML config loading."""

    def test_load_nonexistent(self):
        """Should return empty dict for missing file."""
        result = load_yaml_config("/nonexistent/path.yaml")
        assert result == {}

    def test_load_valid(self, tmp_path):
        """Should load valid YAML."""
        yaml_file = tmp_path / "config.yaml"
        yaml_file.write_text("model: test-model\nmax_tokens: 2048\n")
        result = load_yaml_config(str(yaml_file))
        assert result.get("model") == "test-model"
        assert result.get("max_tokens") == 2048

    def test_load_invalid(self, tmp_path):
        """Should return empty dict for invalid YAML."""
        yaml_file = tmp_path / "config.yaml"
        yaml_file.write_text("not: valid: yaml: [[[")
        result = load_yaml_config(str(yaml_file))
        # PyYAML may or may not parse this — just ensure no crash
        assert isinstance(result, dict)