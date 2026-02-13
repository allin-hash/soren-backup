"""Tests for soren_tools.py"""

import os
import sys
import pytest
from unittest.mock import patch, MagicMock
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from soren_config import SorenConfig
from soren_security import SecurityValidator
from soren_trust import TrustSystem
from soren_logging import SorenLogger
from soren_tools import (
    execute_get_current_time,
    execute_read_file,
    execute_write_file,
    ToolExecutor,
    TOOL_SCHEMAS,
)


@pytest.fixture
def config(tmp_path):
    """Create test config."""
    prompt = tmp_path / "prompt.txt"
    prompt.write_text("test")
    return SorenConfig(
        base_dir=str(tmp_path),
        api_key="sk-test",
        system_prompt_path=str(prompt),
        trust_data_dir=str(tmp_path / "trust"),
        logs_dir=str(tmp_path / "logs"),
        conversations_dir=str(tmp_path / "conversations"),
        critical_files=["important.py"],
    )


@pytest.fixture
def security(config):
    return SecurityValidator(config)


@pytest.fixture
def trust(config):
    return TrustSystem(config)


@pytest.fixture
def logger(config):
    return SorenLogger(config)


@pytest.fixture
def executor(config, security, trust, logger):
    return ToolExecutor(config, security, trust, logger)


class TestGetCurrentTime:
    """Test time tool."""

    def test_returns_string(self):
        """Should return a non-empty string."""
        result = execute_get_current_time()
        assert isinstance(result, str)
        assert len(result) > 0

    def test_contains_date_components(self):
        """Should contain recognizable date/time components."""
        result = execute_get_current_time()
        # Should contain year
        assert str(datetime.now().year) in result


class TestReadFile:
    """Test file reading."""

    def test_read_existing_file(self, security, tmp_path):
        """Should read existing files."""
        test_file = tmp_path / "test.txt"
        test_file.write_text("hello world")

        result = execute_read_file(str(test_file), security=security)
        assert result == "hello world"

    def test_read_nonexistent(self, security, tmp_path):
        """Should return error for missing files."""
        result = execute_read_file(str(tmp_path / "nope.txt"), security=security)
        assert result.startswith("Error:")

    def test_read_blocked_path(self, security):
        """Should return error for blocked paths."""
        result = execute_read_file("/etc/passwd", security=security)
        assert result.startswith("Error:")


class TestWriteFile:
    """Test file writing."""

    def test_write_new_file(self, security, trust, logger, tmp_path):
        """Should create new files."""
        os.environ["SOREN_TEST_MODE"] = "1"
        try:
            target = str(tmp_path / "output.txt")
            result = execute_write_file(
                target, "hello", security=security,
                trust_system=trust, logger=logger,
            )
            assert "Success" in result
            assert os.path.exists(target)
            with open(target) as f:
                assert f.read() == "hello"
        finally:
            del os.environ["SOREN_TEST_MODE"]

    def test_write_critical_file_blocked(self, security, trust, logger, tmp_path):
        """Should block writing to critical files."""
        os.environ["SOREN_TEST_MODE"] = "1"
        try:
            target = str(tmp_path / "important.py")
            result = execute_write_file(
                target, "evil", security=security,
                trust_system=trust, logger=logger,
            )
            assert result.startswith("Error:")
            assert not os.path.exists(target)
        finally:
            del os.environ["SOREN_TEST_MODE"]

    def test_write_outside_base_blocked(self, security, trust, logger):
        """Should block writing outside base directory."""
        os.environ["SOREN_TEST_MODE"] = "1"
        try:
            result = execute_write_file(
                "/tmp/evil.txt", "data", security=security,
                trust_system=trust, logger=logger,
            )
            assert result.startswith("Error:")
        finally:
            del os.environ["SOREN_TEST_MODE"]


class TestToolExecutor:
    """Test the ToolExecutor orchestration."""

    def test_execute_known_tool(self, executor):
        """Should execute known tools."""
        result, is_error = executor.execute("get_current_time", {}, 1, 10)
        assert not is_error
        assert len(result) > 0

    def test_execute_unknown_tool(self, executor):
        """Should return error for unknown tools."""
        result, is_error = executor.execute("nonexistent_tool", {}, 1, 10)
        assert is_error
        assert "Unknown tool" in result

    def test_trust_updated_on_success(self, executor, trust):
        """Trust should increase after successful execution."""
        old_conf = trust.get_confidence("get_current_time")
        executor.execute("get_current_time", {}, 1, 10)
        new_conf = trust.get_confidence("get_current_time")
        assert new_conf > old_conf

    def test_trust_updated_on_failure(self, executor, trust, tmp_path):
        """Trust should decrease after failed execution."""
        # First build some trust
        for _ in range(3):
            executor.execute("get_current_time", {}, 1, 10)
        old_conf = trust.get_confidence("read_file")

        # Now fail
        executor.execute("read_file", {"filepath": str(tmp_path / "nope.txt")}, 1, 10)
        new_conf = trust.get_confidence("read_file")
        assert new_conf < old_conf or old_conf == 0.0  # Can't go below 0


class TestToolSchemas:
    """Test tool schema definitions."""

    def test_schemas_valid(self):
        """All schemas should have required fields."""
        for schema in TOOL_SCHEMAS:
            assert "name" in schema
            assert "description" in schema
            assert "input_schema" in schema
            assert schema["input_schema"]["type"] == "object"

    def test_schema_names_match_registry(self, executor):
        """Schema names should match registered tools."""
        schema_names = {s["name"] for s in TOOL_SCHEMAS}
        registry_names = set(executor._registry.keys())
        assert schema_names == registry_names