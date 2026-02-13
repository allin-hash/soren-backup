#!/usr/bin/env python3
"""
Test suite for delete_file tool.

Tests:
  1. Basic file deletion
  2. Security validation (critical files, blocked dirs, outside project)
  3. Symlink deletion (deletes link, not target)
  4. Directory deletion (should be blocked)
  5. Edge cases (non-existent, permission errors)
"""

import os
import tempfile
import pytest
from pathlib import Path

from soren_config import SorenConfig
from soren_security import SecurityValidator
from soren_tools import execute_delete_file


@pytest.fixture
def test_dir():
    """Create a temporary test directory with various files."""
    with tempfile.TemporaryDirectory() as tmpdir:
        test_path = Path(tmpdir)

        # Create test files
        (test_path / "deletable.txt").write_text("This can be deleted")
        (test_path / "important.txt").write_text("Important content")

        # Create subdirectory with file
        (test_path / "subdir").mkdir()
        (test_path / "subdir" / "nested.txt").write_text("nested")

        # Create symlink
        (test_path / "link_to_deletable.txt").symlink_to(test_path / "deletable.txt")

        yield test_path


@pytest.fixture
def security(test_dir):
    """Create SecurityValidator with test directory as base."""
    config = SorenConfig()
    config.base_dir = str(test_dir)
    return SecurityValidator(config)


def test_basic_deletion(test_dir, security):
    """Test basic file deletion."""
    # Set test mode to auto-approve
    os.environ["SOREN_TEST_MODE"] = "1"

    filepath = test_dir / "deletable.txt"
    assert filepath.exists()

    result = execute_delete_file(
        str(filepath),
        "Testing deletion",
        security
    )

    assert "Success" in result
    assert not filepath.exists()


def test_delete_nonexistent_file(test_dir, security):
    """Test deleting a file that doesn't exist."""
    os.environ["SOREN_TEST_MODE"] = "1"

    result = execute_delete_file(
        str(test_dir / "nonexistent.txt"),
        "Testing",
        security
    )

    assert "Error" in result
    assert "not found" in result.lower()


def test_delete_directory_blocked(test_dir, security):
    """Test that directory deletion is blocked."""
    os.environ["SOREN_TEST_MODE"] = "1"

    result = execute_delete_file(
        str(test_dir / "subdir"),
        "Trying to delete directory",
        security
    )

    assert "Error" in result
    assert "directory" in result.lower()
    assert (test_dir / "subdir").exists()  # Should still exist


def test_delete_critical_file_blocked(test_dir, security):
    """Test that critical files are protected."""
    os.environ["SOREN_TEST_MODE"] = "1"

    # Create a critical file in test dir
    critical_file = test_dir / "soren_core.py"
    critical_file.write_text("# Critical code")

    result = execute_delete_file(
        str(critical_file),
        "Trying to delete critical file",
        security
    )

    assert "Error" in result
    assert "protected" in result.lower() or "critical" in result.lower()
    assert critical_file.exists()  # Should still exist


def test_delete_outside_project_blocked(test_dir, security):
    """Test that files outside project directory are blocked."""
    os.environ["SOREN_TEST_MODE"] = "1"

    # Try to delete a file outside the project (use home directory)
    outside_file = os.path.expanduser("~/some_file.txt")

    result = execute_delete_file(
        outside_file,
        "Trying to delete outside project",
        security
    )

    assert "Error" in result
    assert "outside" in result.lower()


def test_delete_symlink(test_dir, security):
    """Test that deleting a symlink deletes the link, not the target."""
    os.environ["SOREN_TEST_MODE"] = "1"

    link_path = test_dir / "link_to_deletable.txt"
    target_path = test_dir / "deletable.txt"

    assert link_path.exists()
    assert target_path.exists()

    result = execute_delete_file(
        str(link_path),
        "Deleting symlink",
        security
    )

    assert "Success" in result
    assert not link_path.exists()  # Link should be deleted
    assert target_path.exists()    # Target should still exist


def test_delete_with_relative_path(test_dir, security):
    """Test deletion with relative path."""
    os.environ["SOREN_TEST_MODE"] = "1"

    # Save current dir
    original_cwd = os.getcwd()
    try:
        os.chdir(test_dir)

        result = execute_delete_file(
            "deletable.txt",  # Relative path
            "Testing relative path",
            security
        )

        assert "Success" in result
        assert not (test_dir / "deletable.txt").exists()
    finally:
        os.chdir(original_cwd)


def test_delete_in_subdirectory(test_dir, security):
    """Test deleting a file in a subdirectory."""
    os.environ["SOREN_TEST_MODE"] = "1"

    nested_file = test_dir / "subdir" / "nested.txt"
    assert nested_file.exists()

    result = execute_delete_file(
        str(nested_file),
        "Deleting nested file",
        security
    )

    assert "Success" in result
    assert not nested_file.exists()
    assert (test_dir / "subdir").exists()  # Parent dir should still exist


def test_delete_blocked_system_directory(test_dir, security):
    """Test that files in blocked directories are protected."""
    os.environ["SOREN_TEST_MODE"] = "1"

    # Try to delete something in /etc
    result = execute_delete_file(
        "/etc/passwd",
        "Trying to delete system file",
        security
    )

    assert "Error" in result
    assert ("blocked" in result.lower() or "outside" in result.lower())


def test_reason_in_output(test_dir, security):
    """Test that deletion reason appears in success message."""
    os.environ["SOREN_TEST_MODE"] = "1"

    filepath = test_dir / "deletable.txt"
    reason = "This is a test deletion"

    result = execute_delete_file(
        str(filepath),
        reason,
        security
    )

    assert "Success" in result
    assert reason in result


def test_size_in_output(test_dir, security):
    """Test that file size appears in success message."""
    os.environ["SOREN_TEST_MODE"] = "1"

    filepath = test_dir / "deletable.txt"
    file_size = filepath.stat().st_size

    result = execute_delete_file(
        str(filepath),
        "Testing",
        security
    )

    assert "Success" in result
    assert str(file_size) in result or f"{file_size:,}" in result


if __name__ == "__main__":
    # Run with pytest
    pytest.main([__file__, "-v"])
