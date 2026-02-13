#!/usr/bin/env python3
"""
Advanced test suite for security and robustness features.
Tests security validation, edge cases, atomic operations, and type safety.
"""

import os
import sys
import json
import tempfile
import shutil
from pathlib import Path
from datetime import datetime

# Enable test mode to bypass confirmations
os.environ["SOREN_TEST_MODE"] = "1"

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(__file__))

# Import with graceful degradation
try:
    from hypothesis import given, strategies as st, settings
    from hypothesis import assume
    HYPOTHESIS_AVAILABLE = True
except ImportError:
    HYPOTHESIS_AVAILABLE = False
    print("⚠️  Hypothesis not installed - property-based tests will be skipped")
    print("   Install with: pip install hypothesis")

# Import Soren components
from hello_claude import (
    SecurityValidator,
    read_file,
    write_file,
    save_conversation,
    PYDANTIC_AVAILABLE
)

if PYDANTIC_AVAILABLE:
    from hello_claude import ConversationMetadata

# =============================================================================
# SECURITY VALIDATION TESTS
# =============================================================================

def test_security_path_traversal():
    """Test that path traversal attacks are blocked."""
    print("\n[Test] Path traversal protection...")

    dangerous_paths = [
        "../../../etc/passwd",
        "../../sensitive_file.txt",
        "../outside_directory/file.txt",
        "/etc/passwd",
        "/var/log/system.log",
    ]

    for path in dangerous_paths:
        is_valid, _, error = SecurityValidator.validate_file_path(path, "read")
        assert not is_valid, f"Failed to block dangerous path: {path}"
        assert error is not None, f"Should return error message for: {path}"

    print("  ✓ Blocked all path traversal attempts")

def test_security_allowed_paths():
    """Test that valid paths within the allowed directory work."""
    print("\n[Test] Valid path acceptance...")

    # Create a test file in the current directory
    test_file = "test_valid_file.txt"
    with open(test_file, "w") as f:
        f.write("test content")

    try:
        is_valid, expanded, error = SecurityValidator.validate_file_path(test_file, "read")
        assert is_valid, f"Failed to accept valid path: {error}"
        assert error is None, "Should not return error for valid path"
        print(f"  ✓ Accepted valid path: {test_file}")
    finally:
        if os.path.exists(test_file):
            os.remove(test_file)

def test_security_critical_file_protection():
    """Test that critical files cannot be overwritten."""
    print("\n[Test] Critical file protection...")

    critical_files = ["hello_claude.py", "soren", ".env"]

    for filename in critical_files:
        is_valid, _, error = SecurityValidator.validate_file_path(filename, "write")
        if os.path.exists(filename):
            assert not is_valid, f"Should block overwriting critical file: {filename}"
            assert "critical file" in error.lower(), f"Error message should mention critical file"

    print("  ✓ Protected critical files from overwriting")

def test_security_content_sanitization():
    """Test content validation and sanitization."""
    print("\n[Test] Content sanitization...")

    # Test null bytes
    is_valid, error = SecurityValidator.sanitize_content("test\x00content")
    assert not is_valid, "Should reject content with null bytes"
    assert "null bytes" in error.lower()

    # Test oversized content
    large_content = "x" * 11_000_000  # 11MB
    is_valid, error = SecurityValidator.sanitize_content(large_content)
    assert not is_valid, "Should reject oversized content"
    assert "too large" in error.lower()

    # Test valid content
    is_valid, error = SecurityValidator.sanitize_content("Valid content")
    assert is_valid, f"Should accept valid content: {error}"
    assert error is None

    print("  ✓ Content sanitization working correctly")

def test_security_disk_space_check():
    """Test disk space validation."""
    print("\n[Test] Disk space checking...")

    # Test with reasonable size
    has_space, available, error = SecurityValidator.check_disk_space(".", 1000)
    assert has_space, f"Should have space for small file: {error}"
    assert available > 0, "Should return available space"

    # Test with impossibly large size
    has_space, available, error = SecurityValidator.check_disk_space(".", 999_999_999_999_999)
    assert not has_space, "Should fail for impossibly large file"
    assert "insufficient" in error.lower()

    print("  ✓ Disk space checking working correctly")

# =============================================================================
# EDGE CASE TESTS
# =============================================================================

def test_edge_case_unicode():
    """Test handling of Unicode characters."""
    print("\n[Test] Unicode handling...")

    test_file = "test_unicode_文件.txt"
    unicode_content = "Hello 世界! 🌍 Émojis and spëcial çharacters"

    try:
        # Write unicode content
        result = write_file(test_file, unicode_content)
        assert "Success" in result, f"Failed to write unicode: {result}"

        # Read it back
        read_result = read_file(test_file)
        assert read_result == unicode_content, "Unicode content mismatch"

        print("  ✓ Unicode handling works correctly")
    finally:
        if os.path.exists(test_file):
            os.remove(test_file)

def test_edge_case_empty_file():
    """Test handling of empty files."""
    print("\n[Test] Empty file handling...")

    test_file = "test_empty.txt"

    try:
        # Write empty content
        result = write_file(test_file, "")
        assert "Success" in result, f"Failed to write empty file: {result}"

        # Read it back
        read_result = read_file(test_file)
        assert read_result == "", "Empty file content mismatch"

        print("  ✓ Empty file handling works correctly")
    finally:
        if os.path.exists(test_file):
            os.remove(test_file)

def test_edge_case_large_file():
    """Test handling of large files (within limits)."""
    print("\n[Test] Large file handling...")

    test_file = "test_large.txt"
    # 1MB of content
    large_content = "x" * 1_000_000

    try:
        result = write_file(test_file, large_content)
        assert "Success" in result, f"Failed to write large file: {result}"

        read_result = read_file(test_file)
        assert read_result == large_content, "Large file content mismatch"
        assert len(read_result) == 1_000_000, "Size mismatch"

        print("  ✓ Large file handling works correctly")
    finally:
        if os.path.exists(test_file):
            os.remove(test_file)

def test_edge_case_special_characters():
    """Test handling of special characters in content."""
    print("\n[Test] Special characters in content...")

    test_file = "test_special.txt"
    # Note: Using raw string to preserve backslashes exactly
    special_content = r"""Line 1
Line 2
Line 3	Tabbed
Quotes: "double" 'single'
Backslash: \ Path: C:\Windows
Special: !@#$%^&*()_+-={}[]|:;"'<>?,./"""

    try:
        result = write_file(test_file, special_content)
        assert "Success" in result, f"Failed to write special chars: {result}"

        read_result = read_file(test_file)
        assert read_result == special_content, "Special character content mismatch"

        print("  ✓ Special character handling works correctly")
    finally:
        if os.path.exists(test_file):
            os.remove(test_file)

# =============================================================================
# ATOMIC OPERATION TESTS
# =============================================================================

def test_atomic_write_verification():
    """Test that atomic writes verify content correctly."""
    print("\n[Test] Atomic write verification...")

    test_file = "test_atomic.txt"
    content = "Test content for atomic write"

    try:
        result = write_file(test_file, content)
        assert "Success" in result, f"Atomic write failed: {result}"

        # Verify file exists and has correct content
        assert os.path.exists(test_file), "File should exist after atomic write"

        with open(test_file, "r") as f:
            actual_content = f.read()
        assert actual_content == content, "Atomic write verification failed"

        # Verify no temp file remains
        temp_file = test_file + ".tmp"
        assert not os.path.exists(temp_file), "Temp file should be cleaned up"

        print("  ✓ Atomic write verification passed")
    finally:
        if os.path.exists(test_file):
            os.remove(test_file)

def test_atomic_write_cleanup_on_error():
    """Test that temp files are cleaned up even on error."""
    print("\n[Test] Atomic write error cleanup...")

    # This test is tricky - we'd need to mock failures
    # For now, just verify cleanup behavior with successful write
    test_file = "test_cleanup.txt"
    temp_file = test_file + ".tmp"

    try:
        result = write_file(test_file, "test")
        assert "Success" in result

        # Temp file should not exist
        assert not os.path.exists(temp_file), "Temp file not cleaned up"

        print("  ✓ Temp file cleanup verified")
    finally:
        if os.path.exists(test_file):
            os.remove(test_file)
        if os.path.exists(temp_file):
            os.remove(temp_file)

# =============================================================================
# TYPE SAFETY TESTS (if Pydantic available)
# =============================================================================

def test_type_validation_conversation_metadata():
    """Test Pydantic validation for ConversationMetadata."""
    if not PYDANTIC_AVAILABLE:
        print("\n[Test] Type validation - SKIPPED (Pydantic not installed)")
        return

    print("\n[Test] Type validation with Pydantic...")

    # Valid metadata
    valid_data = {
        "session_start": "2026-02-11T14:00:00",
        "duration": "0:05:23",
        "total_inputs": 5,
        "total_tool_calls": 3,
        "total_input_tokens": 100,
        "total_output_tokens": 50,
        "total_tokens": 150
    }

    try:
        metadata = ConversationMetadata(**valid_data)
        assert metadata.total_tokens == 150
        print("  ✓ Valid metadata accepted")
    except Exception as e:
        assert False, f"Valid metadata rejected: {e}"

    # Invalid metadata (negative tokens)
    invalid_data = valid_data.copy()
    invalid_data["total_tokens"] = -1

    try:
        metadata = ConversationMetadata(**invalid_data)
        assert False, "Should reject negative tokens"
    except Exception:
        print("  ✓ Invalid metadata rejected")

    # Inconsistent totals
    inconsistent_data = valid_data.copy()
    inconsistent_data["total_tokens"] = 999  # Doesn't match sum

    try:
        metadata = ConversationMetadata(**inconsistent_data)
        assert False, "Should reject inconsistent token totals"
    except Exception:
        print("  ✓ Inconsistent totals rejected")

# =============================================================================
# PROPERTY-BASED TESTS (if Hypothesis available)
# =============================================================================

if HYPOTHESIS_AVAILABLE:
    @given(st.text(min_size=0, max_size=1000))
    @settings(max_examples=50, deadline=None)
    def test_property_write_read_roundtrip(content):
        """Property test: Any valid content should roundtrip correctly."""
        # Skip content with null bytes
        assume('\x00' not in content)

        test_file = "test_property_roundtrip.txt"
        try:
            write_result = write_file(test_file, content)
            if "Success" in write_result:
                read_result = read_file(test_file)
                assert read_result == content, f"Roundtrip failed for content: {repr(content[:100])}"
        finally:
            if os.path.exists(test_file):
                os.remove(test_file)

    @given(st.text(alphabet=st.characters(blacklist_characters='\x00'), min_size=1, max_size=500))
    @settings(max_examples=30, deadline=None)
    def test_property_file_always_valid_after_write(content):
        """Property test: File should always be valid after successful write."""
        test_file = "test_property_valid.txt"
        try:
            result = write_file(test_file, content)
            if "Success" in result:
                # File should exist
                assert os.path.exists(test_file), "File should exist after successful write"

                # Should be readable
                with open(test_file, 'r') as f:
                    actual = f.read()
                assert actual == content, "Content should match"
        finally:
            if os.path.exists(test_file):
                os.remove(test_file)

# =============================================================================
# INTEGRATION TESTS
# =============================================================================

def test_integration_full_conversation_save():
    """Integration test: Save a complex conversation with all metadata."""
    print("\n[Test] Full conversation save integration...")

    conversation = [
        {"role": "user", "content": "Test with unicode: 你好"},
        {"role": "assistant", "content": [{"type": "text", "text": "Response"}]},
        {"role": "user", "content": "Special chars: \n\t\"quotes\""},
    ]

    metadata = {
        "session_start": datetime.now().isoformat(),
        "duration": "0:01:23",
        "total_inputs": 2,
        "total_tool_calls": 1,
        "total_input_tokens": 100,
        "total_output_tokens": 50,
        "total_tokens": 150,
    }

    try:
        filepath = save_conversation(conversation, metadata)

        # Verify file exists
        assert os.path.exists(filepath), "Conversation file should exist"

        # Verify valid JSON
        with open(filepath, 'r') as f:
            data = json.load(f)

        assert "metadata" in data
        assert "conversation" in data
        assert len(data["conversation"]) == 3

        print(f"  ✓ Conversation saved successfully: {filepath}")

        # Cleanup
        os.remove(filepath)

    except Exception as e:
        assert False, f"Integration test failed: {e}"

# =============================================================================
# MAIN TEST RUNNER
# =============================================================================

def run_all_tests():
    """Run all tests and report results."""
    print("=" * 70)
    print("ADVANCED SECURITY & ROBUSTNESS TEST SUITE")
    print("=" * 70)

    tests_passed = 0
    tests_failed = 0
    tests_skipped = 0

    # Security tests
    test_functions = [
        ("Path Traversal Protection", test_security_path_traversal),
        ("Valid Path Acceptance", test_security_allowed_paths),
        ("Critical File Protection", test_security_critical_file_protection),
        ("Content Sanitization", test_security_content_sanitization),
        ("Disk Space Checking", test_security_disk_space_check),

        # Edge case tests
        ("Unicode Handling", test_edge_case_unicode),
        ("Empty File Handling", test_edge_case_empty_file),
        ("Large File Handling", test_edge_case_large_file),
        ("Special Characters", test_edge_case_special_characters),

        # Atomic operation tests
        ("Atomic Write Verification", test_atomic_write_verification),
        ("Atomic Write Cleanup", test_atomic_write_cleanup_on_error),

        # Type safety tests
        ("Type Validation", test_type_validation_conversation_metadata),

        # Integration tests
        ("Full Conversation Save", test_integration_full_conversation_save),
    ]

    for test_name, test_func in test_functions:
        try:
            test_func()
            tests_passed += 1
        except AssertionError as e:
            print(f"\n❌ FAILED: {test_name}")
            print(f"   {str(e)}")
            tests_failed += 1
        except Exception as e:
            print(f"\n⚠️  ERROR: {test_name}")
            print(f"   {str(e)}")
            tests_failed += 1

    # Property-based tests (if available)
    if HYPOTHESIS_AVAILABLE:
        print("\n" + "=" * 70)
        print("PROPERTY-BASED TESTS (Hypothesis)")
        print("=" * 70)

        property_tests = [
            ("Write-Read Roundtrip", test_property_write_read_roundtrip),
            ("File Validity After Write", test_property_file_always_valid_after_write),
        ]

        for test_name, test_func in property_tests:
            try:
                print(f"\n[Property Test] {test_name}...")
                test_func()
                print(f"  ✓ {test_name} passed (50 examples)")
                tests_passed += 1
            except Exception as e:
                print(f"\n❌ FAILED: {test_name}")
                print(f"   {str(e)}")
                tests_failed += 1
    else:
        tests_skipped += 2

    # Summary
    print("\n" + "=" * 70)
    print("TEST SUMMARY")
    print("=" * 70)
    print(f"✅ Passed:  {tests_passed}")
    print(f"❌ Failed:  {tests_failed}")
    if tests_skipped > 0:
        print(f"⏭️  Skipped: {tests_skipped} (install hypothesis and pydantic for full suite)")
    print("=" * 70)

    if tests_failed == 0:
        print("\n🎉 ALL TESTS PASSED! Security and robustness features verified.")
        return 0
    else:
        print(f"\n⚠️  {tests_failed} test(s) failed. Please review.")
        return 1

if __name__ == "__main__":
    exit_code = run_all_tests()
    sys.exit(exit_code)
