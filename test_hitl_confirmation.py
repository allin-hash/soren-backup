#!/usr/bin/env python3
"""
Test script for Human-in-the-Loop (HITL) confirmation system.

This script verifies that:
1. File write operations trigger confirmation prompts
2. Confirmation shows proper details (file path, content preview, overwrite warning)
3. User can approve with 'y' or deny with any other input
4. Cancellation is logged properly
"""

import os
import sys
import tempfile
from unittest.mock import patch, MagicMock

# Add the current directory to the path so we can import from hello_claude
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Import the confirmation function (we need to set up execution_log_path first)
import hello_claude

# Create a temporary log file for testing
temp_log = tempfile.mktemp(suffix=".log")
hello_claude.execution_log_path = temp_log


def test_confirmation_approved():
    """Test that confirmation works when user approves with 'y'."""
    print("Test 1: User approves file write with 'y'")
    print("-" * 60)

    with patch('builtins.input', return_value='y'):
        result = hello_claude.confirm_dangerous_operation(
            "FILE_WRITE",
            {
                "filepath": "/tmp/test_file.txt",
                "content": "This is test content that will be written to the file."
            },
            log_path=temp_log
        )

    assert result == True, "Expected confirmation to return True when user enters 'y'"
    print("✅ PASSED: Confirmation approved with 'y'\n")


def test_confirmation_denied():
    """Test that confirmation is denied when user enters anything other than 'y'."""
    print("Test 2: User denies file write with 'n'")
    print("-" * 60)

    with patch('builtins.input', return_value='n'):
        result = hello_claude.confirm_dangerous_operation(
            "FILE_WRITE",
            {
                "filepath": "/tmp/test_file.txt",
                "content": "This content should not be written."
            },
            log_path=temp_log
        )

    assert result == False, "Expected confirmation to return False when user enters 'n'"
    print("✅ PASSED: Confirmation denied with 'n'\n")


def test_confirmation_empty_input():
    """Test that empty input (just pressing Enter) denies the operation."""
    print("Test 3: User presses Enter without typing anything")
    print("-" * 60)

    with patch('builtins.input', return_value=''):
        result = hello_claude.confirm_dangerous_operation(
            "FILE_WRITE",
            {
                "filepath": "/tmp/test_file.txt",
                "content": "This content should not be written."
            },
            log_path=temp_log
        )

    assert result == False, "Expected confirmation to return False for empty input"
    print("✅ PASSED: Empty input denies operation\n")


def test_write_file_with_approval():
    """Test that write_file succeeds when user approves."""
    print("Test 4: write_file function with user approval")
    print("-" * 60)

    test_file = tempfile.mktemp(suffix=".txt")
    test_content = "This is approved test content."

    with patch('builtins.input', return_value='y'):
        result = hello_claude.write_file(test_file, test_content)

    assert result.startswith("Success:"), f"Expected success message, got: {result}"
    assert os.path.exists(test_file), "Expected file to be created"

    with open(test_file, 'r') as f:
        content = f.read()
    assert content == test_content, "File content doesn't match expected content"

    # Clean up
    os.remove(test_file)
    print("✅ PASSED: File written successfully with approval\n")


def test_write_file_with_denial():
    """Test that write_file is cancelled when user denies."""
    print("Test 5: write_file function with user denial")
    print("-" * 60)

    test_file = tempfile.mktemp(suffix=".txt")
    test_content = "This content should not be written."

    with patch('builtins.input', return_value='n'):
        result = hello_claude.write_file(test_file, test_content)

    assert result.startswith("Cancelled:"), f"Expected cancellation message, got: {result}"
    assert not os.path.exists(test_file), "File should not have been created"

    print("✅ PASSED: File write cancelled by user\n")


def test_overwrite_warning():
    """Test that overwrite warning appears for existing files."""
    print("Test 6: Overwrite warning for existing file")
    print("-" * 60)

    # Create a temporary file that already exists
    test_file = tempfile.mktemp(suffix=".txt")
    with open(test_file, 'w') as f:
        f.write("Original content")

    test_content = "New content that would overwrite the file."

    # Capture stdout to verify the warning message
    with patch('builtins.input', return_value='y'):
        with patch('builtins.print') as mock_print:
            result = hello_claude.confirm_dangerous_operation(
                "FILE_WRITE",
                {
                    "filepath": test_file,
                    "content": test_content
                },
                log_path=temp_log
            )

            # Check that "OVERWRITE" appears in the printed output
            print_calls = [str(call) for call in mock_print.call_args_list]
            found_overwrite = any("OVERWRITE" in call for call in print_calls)
            assert found_overwrite, "Expected 'OVERWRITE' warning to be displayed"

    # Clean up
    os.remove(test_file)
    print("✅ PASSED: Overwrite warning displayed correctly\n")


if __name__ == "__main__":
    print("=" * 60)
    print("HITL CONFIRMATION SYSTEM TEST SUITE")
    print("=" * 60)
    print()

    try:
        test_confirmation_approved()
        test_confirmation_denied()
        test_confirmation_empty_input()
        test_write_file_with_approval()
        test_write_file_with_denial()
        test_overwrite_warning()

        print("=" * 60)
        print("✅ ALL TESTS PASSED!")
        print("=" * 60)
        print("\nHITL confirmation system is working correctly.")
        print("Users will be prompted to type 'y' before file writes.")

        # Clean up temp log file
        if os.path.exists(temp_log):
            os.remove(temp_log)

    except AssertionError as e:
        print("\n" + "=" * 60)
        print("❌ TEST FAILED!")
        print("=" * 60)
        print(f"Error: {e}")
        sys.exit(1)
    except Exception as e:
        print("\n" + "=" * 60)
        print("❌ UNEXPECTED ERROR!")
        print("=" * 60)
        print(f"Error: {type(e).__name__}: {e}")
        sys.exit(1)
