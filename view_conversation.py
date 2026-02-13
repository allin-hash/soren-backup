#!/usr/bin/env python3
"""Utility to view saved conversation files."""

import os
import json
import sys
from datetime import datetime

def list_conversations():
    """List all saved conversation files."""
    conv_dir = "conversations"

    if not os.path.exists(conv_dir):
        print("No conversations directory found.")
        return []

    files = [f for f in os.listdir(conv_dir) if f.endswith('.json')]

    if not files:
        print("No saved conversations found.")
        return []

    # Sort by modification time (newest first)
    files.sort(key=lambda x: os.path.getmtime(os.path.join(conv_dir, x)), reverse=True)

    print("\n" + "=" * 70)
    print("SAVED CONVERSATIONS")
    print("=" * 70)

    for i, filename in enumerate(files, 1):
        filepath = os.path.join(conv_dir, filename)
        file_size = os.path.getsize(filepath) / 1024  # KB
        mod_time = datetime.fromtimestamp(os.path.getmtime(filepath))

        print(f"\n{i}. {filename}")
        print(f"   Size: {file_size:.1f} KB")
        print(f"   Modified: {mod_time.strftime('%Y-%m-%d %H:%M:%S')}")

    print("\n" + "=" * 70)
    return files

def view_conversation(filename):
    """View the contents of a conversation file."""
    filepath = os.path.join("conversations", filename)

    if not os.path.exists(filepath):
        print(f"Error: File not found: {filepath}")
        return

    with open(filepath, 'r') as f:
        data = json.load(f)

    # Display metadata
    print("\n" + "=" * 70)
    print("CONVERSATION METADATA")
    print("=" * 70)

    metadata = data.get("metadata", {})
    print(f"Timestamp: {metadata.get('timestamp', 'N/A')}")
    print(f"Duration: {metadata.get('duration', 'N/A')}")
    print(f"User inputs: {metadata.get('total_user_inputs', 0)}")
    print(f"Tool calls: {metadata.get('total_tool_calls', 0)}")
    print(f"Total tokens: {metadata.get('total_tokens', 0)} "
          f"(in: {metadata.get('total_input_tokens', 0)}, "
          f"out: {metadata.get('total_output_tokens', 0)})")
    print(f"Model: {metadata.get('model', 'N/A')}")

    # Display conversation
    print("\n" + "=" * 70)
    print("CONVERSATION HISTORY")
    print("=" * 70 + "\n")

    conversation = data.get("conversation", [])

    for i, message in enumerate(conversation, 1):
        role = message.get("role", "unknown")
        content = message.get("content", "")

        if role == "user":
            # User messages can be text or tool results
            if isinstance(content, str):
                print(f"[{i}] USER: {content}")
            elif isinstance(content, list):
                # Tool results
                print(f"[{i}] TOOL RESULTS:")
                for item in content:
                    if item.get("type") == "tool_result":
                        tool_id = item.get("tool_use_id", "unknown")
                        result = item.get("content", "")
                        print(f"    → {tool_id}: {result[:100]}{'...' if len(result) > 100 else ''}")

        elif role == "assistant":
            # Assistant messages can have text and/or tool use
            if isinstance(content, list):
                texts = []
                tools = []

                for block in content:
                    if isinstance(block, dict):
                        if block.get("type") == "text":
                            texts.append(block.get("text", ""))
                        elif block.get("type") == "tool_use":
                            tool_name = block.get("name", "unknown")
                            tool_input = block.get("input", {})
                            tools.append((tool_name, tool_input))
                    elif hasattr(block, 'type'):
                        if block.type == "text":
                            texts.append(block.text)
                        elif block.type == "tool_use":
                            tools.append((block.name, block.input))

                if texts:
                    print(f"[{i}] ASSISTANT: {' '.join(texts)}")

                if tools:
                    print(f"[{i}] TOOL CALLS:")
                    for tool_name, tool_input in tools:
                        if tool_input:
                            params = ", ".join(f"{k}={v}" for k, v in tool_input.items())
                            print(f"    → {tool_name}({params})")
                        else:
                            print(f"    → {tool_name}()")

        print()

    print("=" * 70 + "\n")

def main():
    """Main entry point."""
    if len(sys.argv) > 1:
        # View specific file
        filename = sys.argv[1]
        if not filename.endswith('.json'):
            filename += '.json'
        view_conversation(filename)
    else:
        # List all conversations
        files = list_conversations()

        if files:
            print("\nUsage:")
            print(f"  python3 {sys.argv[0]} <filename>    # View a specific conversation")
            print(f"  python3 {sys.argv[0]}               # List all conversations")
            print()

if __name__ == "__main__":
    main()
