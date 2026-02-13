"""Tests for soren_security.py"""

import os
import sys
import pytest
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from soren_config import SorenConfig
from soren_security import SecurityValidator


@pytest.fixture
def config(tmp_path):
    """Create a config with tmp_path as base directory."""
    return SorenConfig(
        base_dir=str(tmp_path),
        api_key="sk-test",
        system_prompt_path=str(tmp_path / "prompt.txt"),
        critical_files=["important.py", ".env"],
        blocked_directories=["/etc", "/var"],
    )


@pytest.fixture
def security(config):
    """Create a SecurityValidator."""
    return SecurityValidator(config)


class TestReadValidation:
    """Test file read validation."""

    def test_valid_read(self, security, tmp_path):
        """Should allow reading files within base directory."""
        test_file = tmp_path / "test.txt"
        test_file.write_text("hello")

        is_valid, resolved, error = security.validate_read(str(test_file))
        assert is_valid
        assert error is None

    def test_nonexistent_file(self, security, tmp_path):
        """Should reject reading nonexistent files."""
        is_valid, _, error = security.validate_read(str(tmp_path / "nope.txt"))
        assert not is_valid
        assert "not found" in error.lower()

    def test_directory_read(self, security, tmp_path):
        """Should reject reading directories."""
        is_valid, _, error = security.validate_read(str(tmp_path))
        assert not is_valid
        assert "not a file" in error.lower()

    def test_blocked_directory(self, security):
        """Should reject reading from blocked directories."""
        is_valid, _, error = security.validate_read("/etc/passwd")
        assert not is_valid
        assert "blocked" in error.lower()

    def test_empty_path(self, security):
        """Should reject empty paths."""
        is_valid, _, error = security.validate_read("")
        assert not is_valid


class TestWriteValidation:
    """Test file write validation."""

    def test_valid_write(self, security, tmp_path):
        """Should allow writing within base directory."""
        target = str(tmp_path / "output.txt")
        is_valid, resolved, error = security.validate_write(target, "hello")
        assert is_valid
        assert error is None

    def test_write_outside_base(self, security):
        """Should reject writing outside base directory."""
        is_valid, _, error = security.validate_write("/tmp/evil.txt", "data")
        assert not is_valid
        assert "outside" in error.lower()

    def test_write_critical_file(self, security, tmp_path):
        """Should reject overwriting critical files."""
        is_valid, _, error = security.validate_write(
            str(tmp_path / "important.py"), "overwrite"
        )
        assert not is_valid
        assert "protected" in error.lower()

    def test_write_env_file(self, security, tmp_path):
        """Should reject overwriting .env."""
        is_valid, _, error = security.validate_write(
            str(tmp_path / ".env"), "secrets"
        )
        assert not is_valid
        assert "protected" in error.lower()

    def test_write_blocked_directory(self, security):
        """Should reject writing to blocked directories."""
        is_valid, _, error = security.validate_write("/etc/evil.conf", "data")
        assert not is_valid

    def test_write_too_large(self, security, tmp_path):
        """Should reject content exceeding max size."""
        security.max_file_size = 100  # 100 bytes
        content = "x" * 200
        is_valid, _, error = security.validate_write(
            str(tmp_path / "big.txt"), content
        )
        assert not is_valid
        assert "too large" in error.lower()

    def test_write_null_bytes(self, security, tmp_path):
        """Should reject content with null bytes."""
        is_valid, _, error = security.validate_write(
            str(tmp_path / "binary.txt"), "hello\x00world"
        )
        assert not is_valid
        assert "null" in error.lower()

    def test_write_nonexistent_parent(self, security, tmp_path):
        """Should reject writing when parent directory doesn't exist."""
        is_valid, _, error = security.validate_write(
            str(tmp_path / "nonexistent" / "file.txt"), "data"
        )
        assert not is_valid
        assert "parent" in error.lower() or "does not exist" in error.lower()


class TestOperationDescription:
    """Test human-readable operation descriptions."""

    def test_write_description(self, security, tmp_path):
        """Should generate readable write description."""
        desc = security.describe_operation(
            "write", str(tmp_path / "test.txt"), "hello world"
        )
        assert "FILE_WRITE" in desc
        assert "hello world" in desc

    def test_read_description(self, security, tmp_path):
        """Should generate readable read description."""
        desc = security.describe_operation("read", str(tmp_path / "test.txt"))
        assert "FILE_READ" in desc