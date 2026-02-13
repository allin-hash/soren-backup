#!/usr/bin/env python3
"""
soren_persistence.py — Conversation saving, loading, resumption, and search.

Conversations are stored as JSON files with:
  - Unique session IDs
  - Full message history
  - Metadata (tokens, duration, tool calls)
  - Searchable content index

Supports:
  --resume         Load the most recent conversation
  --resume <id>    Load a specific conversation by session ID
  --list [N]       List N most recent conversations
  --search "query" Search conversations by content
"""

import json
import os
import re
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from soren_config import SorenConfig


class ConversationStore:
    """Manages conversation persistence, retrieval, and search."""

    def __init__(self, config: SorenConfig):
        self.config = config
        self.conversations_dir = config.conversations_dir
        os.makedirs(self.conversations_dir, exist_ok=True)

    def save(
        self,
        session_id: str,
        conversation: List[Dict[str, Any]],
        metadata: Dict[str, Any],
    ) -> str:
        """
        Save a conversation to disk.

        Args:
            session_id: Unique session identifier
            conversation: List of message dicts (role, content)
            metadata: Session metadata (tokens, duration, etc.)

        Returns:
            Path to saved file
        """
        timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        filename = f"conversation_{timestamp}_{session_id}.json"
        filepath = os.path.join(self.conversations_dir, filename)

        # Build searchable text index from conversation
        search_text = self._extract_search_text(conversation)

        data = {
            "session_id": session_id,
            "metadata": {
                "saved_at": datetime.now().isoformat(),
                "session_start": metadata.get("session_start"),
                "session_end": datetime.now().isoformat(),
                "duration": metadata.get("duration"),
                "total_user_inputs": metadata.get("total_inputs", 0),
                "total_tool_calls": metadata.get("total_tool_calls", 0),
                "total_input_tokens": metadata.get("total_input_tokens", 0),
                "total_output_tokens": metadata.get("total_output_tokens", 0),
                "total_tokens": metadata.get("total_tokens", 0),
                "model": self.config.model,
                "resumed_from": metadata.get("resumed_from"),
            },
            "search_index": search_text,
            "conversation": conversation,
        }

        # Atomic write
        tmp_path = filepath + ".tmp"
        with open(tmp_path, "w") as f:
            json.dump(data, f, indent=2, default=str)
        os.replace(tmp_path, filepath)

        return filepath

    def load_latest(self) -> Optional[Tuple[str, List[Dict[str, Any]], Dict[str, Any]]]:
        """
        Load the most recent conversation.

        Returns:
            (session_id, conversation, metadata) or None if no conversations exist
        """
        files = self._list_files()
        if not files:
            return None
        return self._load_file(files[0])

    def load_by_id(self, session_id: str) -> Optional[Tuple[str, List[Dict[str, Any]], Dict[str, Any]]]:
        """
        Load a conversation by session ID (or partial ID).

        Returns:
            (session_id, conversation, metadata) or None if not found
        """
        files = self._list_files()
        for filepath in files:
            if session_id in os.path.basename(filepath):
                return self._load_file(filepath)

        # Try loading and checking session_id field
        for filepath in files:
            try:
                with open(filepath, "r") as f:
                    data = json.load(f)
                if data.get("session_id", "").startswith(session_id):
                    return self._parse_loaded(data)
            except (json.JSONDecodeError, KeyError):
                continue

        return None

    def list_recent(self, count: int = 10) -> List[Dict[str, Any]]:
        """
        List recent conversations with summary info.

        Returns:
            List of dicts with session_id, timestamp, duration, message_count, preview
        """
        files = self._list_files()
        results = []

        for filepath in files[:count]:
            try:
                with open(filepath, "r") as f:
                    data = json.load(f)

                meta = data.get("metadata", {})
                conversation = data.get("conversation", [])

                # Get first user message as preview
                preview = ""
                for msg in conversation:
                    if msg.get("role") == "user":
                        content = msg.get("content", "")
                        if isinstance(content, str):
                            preview = content[:80]
                            break
                        elif isinstance(content, list):
                            # Could be tool results
                            preview = str(content[0])[:80] if content else ""
                            break

                results.append({
                    "session_id": data.get("session_id", "unknown"),
                    "timestamp": meta.get("saved_at", "unknown"),
                    "duration": meta.get("duration", "unknown"),
                    "messages": len(conversation),
                    "tokens": meta.get("total_tokens", 0),
                    "preview": preview,
                    "filepath": filepath,
                })
            except (json.JSONDecodeError, KeyError):
                continue

        return results

    def search(self, query: str, max_results: int = 10) -> List[Dict[str, Any]]:
        """
        Search conversations by content.

        Args:
            query: Search string (case-insensitive)
            max_results: Maximum results to return

        Returns:
            List of matching conversation summaries
        """
        query_lower = query.lower()
        files = self._list_files()
        results = []

        for filepath in files:
            if len(results) >= max_results:
                break

            try:
                with open(filepath, "r") as f:
                    data = json.load(f)

                # Search in index first (fast)
                search_text = data.get("search_index", "").lower()
                if query_lower not in search_text:
                    continue

                # Find matching context
                context = self._find_match_context(search_text, query_lower)

                meta = data.get("metadata", {})
                results.append({
                    "session_id": data.get("session_id", "unknown"),
                    "timestamp": meta.get("saved_at", "unknown"),
                    "messages": len(data.get("conversation", [])),
                    "match_context": context,
                    "filepath": filepath,
                })
            except (json.JSONDecodeError, KeyError):
                continue

        return results

    def prepare_resumption(
        self,
        conversation: List[Dict[str, Any]],
        max_tokens_estimate: int = 100_000,
    ) -> List[Dict[str, Any]]:
        """
        Prepare a conversation for resumption, managing context window.

        If the conversation is too long, keeps the system-level context
        (first few messages) and the most recent messages, with a summary
        marker in between.

        Args:
            conversation: Full conversation history
            max_tokens_estimate: Rough token budget for context

        Returns:
            Trimmed conversation suitable for resumption
        """
        # Rough estimate: 4 chars per token
        total_chars = sum(
            len(json.dumps(msg, default=str)) for msg in conversation
        )
        estimated_tokens = total_chars // 4

        if estimated_tokens <= max_tokens_estimate:
            return conversation

        # Need to trim. Keep first 2 messages and last N messages
        # that fit within budget
        keep_start = min(2, len(conversation))
        remaining_budget = max_tokens_estimate * 4 - sum(
            len(json.dumps(conversation[i], default=str))
            for i in range(keep_start)
        )

        # Walk backwards from end, accumulating messages
        keep_end = []
        for msg in reversed(conversation[keep_start:]):
            msg_size = len(json.dumps(msg, default=str))
            if remaining_budget - msg_size < 0:
                break
            keep_end.insert(0, msg)
            remaining_budget -= msg_size

        # Build trimmed conversation with context marker
        trimmed = conversation[:keep_start]
        if len(keep_end) < len(conversation) - keep_start:
            trimmed.append({
                "role": "user",
                "content": (
                    "[CONTEXT NOTE: This is a resumed conversation. "
                    f"Some earlier messages ({len(conversation) - keep_start - len(keep_end)} messages) "
                    "were trimmed to fit context window. The conversation continues below.]"
                ),
            })
            trimmed.append({
                "role": "assistant",
                "content": (
                    "Understood. I'm continuing from our previous conversation. "
                    "I can see the recent context. How can I help?"
                ),
            })
        trimmed.extend(keep_end)

        return trimmed

    def _list_files(self) -> List[str]:
        """List conversation files sorted by modification time (newest first)."""
        if not os.path.isdir(self.conversations_dir):
            return []

        files = [
            os.path.join(self.conversations_dir, f)
            for f in os.listdir(self.conversations_dir)
            if f.startswith("conversation_") and f.endswith(".json")
        ]
        files.sort(key=lambda f: os.path.getmtime(f), reverse=True)
        return files

    def _load_file(self, filepath: str) -> Optional[Tuple[str, List[Dict[str, Any]], Dict[str, Any]]]:
        """Load and parse a conversation file."""
        try:
            with open(filepath, "r") as f:
                data = json.load(f)
            return self._parse_loaded(data)
        except (json.JSONDecodeError, KeyError, FileNotFoundError):
            return None

    def _parse_loaded(self, data: dict) -> Tuple[str, List[Dict[str, Any]], Dict[str, Any]]:
        """Parse loaded conversation data into components."""
        session_id = data.get("session_id", "unknown")
        conversation = data.get("conversation", [])
        metadata = data.get("metadata", {})
        return session_id, conversation, metadata

    def _extract_search_text(self, conversation: List[Dict[str, Any]]) -> str:
        """Extract searchable text from conversation messages."""
        parts = []
        for msg in conversation:
            content = msg.get("content", "")
            if isinstance(content, str):
                parts.append(content)
            elif isinstance(content, list):
                for item in content:
                    if isinstance(item, dict):
                        # Tool results or text blocks
                        if "text" in item:
                            parts.append(item["text"])
                        elif "content" in item:
                            parts.append(str(item["content"]))
                    elif hasattr(item, "text"):
                        parts.append(item.text)
        return " ".join(parts)

    def _find_match_context(self, text: str, query: str, context_chars: int = 80) -> str:
        """Find the query in text and return surrounding context."""
        idx = text.find(query)
        if idx == -1:
            return ""
        start = max(0, idx - context_chars)
        end = min(len(text), idx + len(query) + context_chars)
        context = text[start:end]
        if start > 0:
            context = "..." + context
        if end < len(text):
            context = context + "..."
        return context


def generate_session_id() -> str:
    """Generate a short, unique session ID."""
    return uuid.uuid4().hex[:12]


def format_conversation_list(conversations: List[Dict[str, Any]]) -> str:
    """Format conversation list for terminal display."""
    if not conversations:
        return "No conversations found."

    lines = [
        f"{'#':<4} {'Session ID':<14} {'Date':<22} {'Msgs':<6} {'Tokens':<8} {'Preview'}",
        "-" * 80,
    ]

    for i, conv in enumerate(conversations, 1):
        ts = conv.get("timestamp", "")
        if "T" in ts:
            ts = ts.split("T")[0] + " " + ts.split("T")[1][:8]

        lines.append(
            f"{i:<4} {conv['session_id']:<14} {ts:<22} "
            f"{conv['messages']:<6} {conv['tokens']:<8} "
            f"{conv['preview'][:30]}"
        )

    return "\n".join(lines)


def format_search_results(results: List[Dict[str, Any]]) -> str:
    """Format search results for terminal display."""
    if not results:
        return "No matching conversations found."

    lines = [f"Found {len(results)} matching conversation(s):\n"]

    for i, result in enumerate(results, 1):
        lines.append(f"  {i}. Session: {result['session_id']}")
        lines.append(f"     Date: {result['timestamp']}")
        lines.append(f"     Messages: {result['messages']}")
        if result.get("match_context"):
            lines.append(f"     Context: {result['match_context']}")
        lines.append("")

    return "\n".join(lines)