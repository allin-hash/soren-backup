#!/usr/bin/env python3
"""Test script to verify conversation saving functionality."""

import os
import json
from datetime import datetime

# Standalone versions of the functions for testing (copied from hello_claude.py)
def create_conversation_dir():
    """Create conversations directory if it doesn't exist."""
    conv_dir = "conversations"
    if not os.path.exists(conv_dir):
        os.makedirs(conv_dir)
    return conv_dir

def save_conversation(conversation, session_metadata):
    """
    Save the full conversation history to a JSON file with timestamp.

    Args:
        conversation: List of message dictionaries (role, content)
        session_metadata: Dictionary with session info (tokens, duration, etc.)

    Returns:
        Path to the saved conversation file
    """
    # Create conversations directory
    conv_dir = create_conversation_dir()

    # Generate timestamped filename
    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    filename = f"conversation_{timestamp}.json"
    filepath = os.path.join(conv_dir, filename)

    # Build the complete conversation data
    conversation_data = {
        "metadata": {
            "timestamp": datetime.now().isoformat(),
            "session_start": session_metadata.get("session_start"),
            "session_end": datetime.now().isoformat(),
            "duration": session_metadata.get("duration"),
            "total_user_inputs": session_metadata.get("total_inputs", 0),
            "total_tool_calls": session_metadata.get("total_tool_calls", 0),
            "total_input_tokens": session_metadata.get("total_input_tokens", 0),
            "total_output_tokens": session_metadata.get("total_output_tokens", 0),
            "total_tokens": session_metadata.get("total_tokens", 0),
            "model": "claude-sonnet-4-5-20250929"
        },
        "conversation": conversation
    }

    # Save to JSON file
    with open(filepath, "w") as f:
        json.dump(conversation_data, f, indent=2, default=str)

    return filepath

def test_conversation_saving():
    """Test that conversation saving creates proper JSON files."""

    print("=" * 60)
    print("TESTING CONVERSATION SAVING")
    print("=" * 60)

    # Test 1: Create conversations directory
    print("\n[Test 1] Creating conversations directory...")
    conv_dir = create_conversation_dir()
    assert os.path.exists(conv_dir), "Conversations directory not created"
    print(f"✓ Directory created: {conv_dir}")

    # Test 2: Save a test conversation
    print("\n[Test 2] Saving test conversation...")
    test_conversation = [
        {"role": "user", "content": "Hello, what's the time?"},
        {
            "role": "assistant",
            "content": [
                {"type": "tool_use", "id": "test_123", "name": "get_current_time", "input": {}}
            ]
        },
        {
            "role": "user",
            "content": [
                {"type": "tool_result", "tool_use_id": "test_123", "content": "Monday, February 11, 2026 at 02:30:00 PM"}
            ]
        },
        {
            "role": "assistant",
            "content": [
                {"type": "text", "text": "It's Monday, February 11, 2026 at 2:30 PM."}
            ]
        }
    ]

    test_metadata = {
        "session_start": "2026-02-11T14:00:00",
        "duration": "0:05:23",
        "total_inputs": 1,
        "total_tool_calls": 1,
        "total_input_tokens": 150,
        "total_output_tokens": 75,
        "total_tokens": 225
    }

    filepath = save_conversation(test_conversation, test_metadata)
    print(f"✓ Conversation saved to: {filepath}")

    # Test 3: Verify file exists and is valid JSON
    print("\n[Test 3] Verifying saved file...")
    assert os.path.exists(filepath), "Conversation file not found"

    with open(filepath, 'r') as f:
        data = json.load(f)

    assert "metadata" in data, "Missing metadata"
    assert "conversation" in data, "Missing conversation"
    print("✓ File is valid JSON with correct structure")

    # Test 4: Verify metadata
    print("\n[Test 4] Verifying metadata...")
    metadata = data["metadata"]
    assert metadata["total_user_inputs"] == 1
    assert metadata["total_tool_calls"] == 1
    assert metadata["total_tokens"] == 225
    assert metadata["model"] == "claude-sonnet-4-5-20250929"
    print("✓ Metadata is correct")

    # Test 5: Verify conversation content
    print("\n[Test 5] Verifying conversation content...")
    conv = data["conversation"]
    assert len(conv) == 4, f"Expected 4 messages, got {len(conv)}"
    assert conv[0]["role"] == "user"
    assert conv[1]["role"] == "assistant"
    print("✓ Conversation content preserved correctly")

    # Test 6: Display file size
    print("\n[Test 6] Checking file size...")
    file_size = os.path.getsize(filepath)
    file_size_kb = file_size / 1024
    print(f"✓ File size: {file_size} bytes ({file_size_kb:.2f} KB)")

    # Clean up test file
    print(f"\n[Cleanup] Removing test file: {filepath}")
    os.remove(filepath)
    print("✓ Test file removed")

    print("\n" + "=" * 60)
    print("ALL TESTS PASSED ✓")
    print("=" * 60)
    print("\nConversation saving is working correctly!")
    print(f"Conversations will be saved to: {os.path.abspath(conv_dir)}/")
    print("\n")

if __name__ == "__main__":
    test_conversation_saving()
