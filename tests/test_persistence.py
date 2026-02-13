"""Tests for soren_persistence.py"""

import os
import sys
import json
import pytest
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from soren_config import SorenConfig
from soren_persistence import (
    ConversationStore,
    generate_session_id,
    format_conversation_list,
    format_search_results,
)


@pytest.fixture
def config(tmp_path):
    return SorenConfig(
        api_key="sk-test",
        conversations_dir=str(tmp_path / "conversations"),
        system_prompt_path=str(tmp_path / "prompt.txt"),
    )


@pytest.fixture
def store(config):
    return ConversationStore(config)


def make_conversation(messages=None):
    """Helper to create a test conversation."""
    if messages is None:
        messages = [
            {"role": "user", "content": "Hello Soren"},
            {"role": "assistant", "content": "Hello! How can I help?"},
            {"role": "user", "content": "What time is it?"},
            {"role": "assistant", "content": "It's 3:00 PM."},
        ]
    return messages


def make_metadata(**overrides):
    """Helper to create test metadata."""
    defaults = {
        "session_start": "2025-01-01T00:00:00",
        "duration": "0:05:00",
        "total_inputs": 2,
        "total_tool_calls": 1,
        "total_input_tokens": 100,
        "total_output_tokens": 50,
        "total_tokens": 150,
    }
    defaults.update(overrides)
    return defaults


class TestSaveAndLoad:
    """Test conversation save/load cycle."""

    def test_save_creates_file(self, store):
        """Saving should create a JSON file."""
        filepath = store.save("test123", make_conversation(), make_metadata())
        assert os.path.exists(filepath)
        assert filepath.endswith(".json")

    def test_save_valid_json(self, store):
        """Saved file should be valid JSON."""
        filepath = store.save("test123", make_conversation(), make_metadata())
        with open(filepath) as f:
            data = json.load(f)
        assert "session_id" in data
        assert "conversation" in data
        assert "metadata" in data

    def test_load_latest(self, store):
        """Should load the most recently saved conversation."""
        store.save("first", make_conversation(), make_metadata())
        time.sleep(0.1)  # Ensure different mtime
        store.save("second", make_conversation(), make_metadata())

        result = store.load_latest()
        assert result is not None
        session_id, conversation, metadata = result
        assert session_id == "second"

    def test_load_by_id(self, store):
        """Should load a specific conversation by ID."""
        store.save("target123", make_conversation(), make_metadata())
        store.save("other456", make_conversation(), make_metadata())

        result = store.load_by_id("target123")
        assert result is not None
        session_id, _, _ = result
        assert session_id == "target123"

    def test_load_by_partial_id(self, store):
        """Should find conversation by partial ID."""
        store.save("abcdef123456", make_conversation(), make_metadata())

        result = store.load_by_id("abcdef")
        assert result is not None

    def test_load_nonexistent(self, store):
        """Should return None for nonexistent ID."""
        result = store.load_by_id("nonexistent")
        assert result is None

    def test_load_latest_empty(self, store):
        """Should return None when no conversations exist."""
        result = store.load_latest()
        assert result is None


class TestListRecent:
    """Test conversation listing."""

    def test_list_empty(self, store):
        """Should return empty list when no conversations."""
        result = store.list_recent()
        assert result == []

    def test_list_returns_summaries(self, store):
        """Should return summary info for each conversation."""
        store.save("sess1", make_conversation(), make_metadata())
        store.save("sess2", make_conversation(), make_metadata())

        result = store.list_recent()
        assert len(result) == 2
        for item in result:
            assert "session_id" in item
            assert "timestamp" in item
            assert "messages" in item

    def test_list_respects_count(self, store):
        """Should limit results to requested count."""
        for i in range(5):
            store.save(f"sess{i}", make_conversation(), make_metadata())
            time.sleep(0.05)

        result = store.list_recent(count=3)
        assert len(result) == 3

    def test_list_newest_first(self, store):
        """Should return newest conversations first."""
        store.save("old", make_conversation(), make_metadata())
        time.sleep(0.1)
        store.save("new", make_conversation(), make_metadata())

        result = store.list_recent()
        assert result[0]["session_id"] == "new"


class TestSearch:
    """Test conversation search."""

    def test_search_finds_match(self, store):
        """Should find conversations containing search term."""
        conv = [
            {"role": "user", "content": "Tell me about quantum physics"},
            {"role": "assistant", "content": "Quantum physics is fascinating."},
        ]
        store.save("quantum_sess", conv, make_metadata())

        results = store.search("quantum")
        assert len(results) == 1
        assert results[0]["session_id"] == "quantum_sess"

    def test_search_case_insensitive(self, store):
        """Search should be case-insensitive."""
        conv = [{"role": "user", "content": "HELLO WORLD"}]
        store.save("hello_sess", conv, make_metadata())

        results = store.search("hello world")
        assert len(results) == 1

    def test_search_no_match(self, store):
        """Should return empty for no matches."""
        conv = [{"role": "user", "content": "hello"}]
        store.save("sess", conv, make_metadata())

        results = store.search("nonexistent_term_xyz")
        assert len(results) == 0

    def test_search_max_results(self, store):
        """Should respect max_results limit."""
        for i in range(10):
            conv = [{"role": "user", "content": f"common term {i}"}]
            store.save(f"sess{i}", conv, make_metadata())
            time.sleep(0.05)

        results = store.search("common term", max_results=3)
        assert len(results) == 3


class TestResumption:
    """Test conversation resumption with context management."""

    def test_short_conversation_unchanged(self, store):
        """Short conversations should pass through unchanged."""
        conv = make_conversation()
        result = store.prepare_resumption(conv, max_tokens_estimate=100_000)
        assert result == conv

    def test_long_conversation_trimmed(self, store):
        """Long conversations should be trimmed with context marker."""
        # Create a very long conversation
        conv = []
        for i in range(100):
            conv.append({"role": "user", "content": f"Message {i} " + "x" * 500})
            conv.append({"role": "assistant", "content": f"Response {i} " + "y" * 500})

        result = store.prepare_resumption(conv, max_tokens_estimate=1000)
        assert len(result) < len(conv)

        # Should contain context marker
        has_marker = any(
            "resumed conversation" in str(msg.get("content", "")).lower()
            for msg in result
        )
        assert has_marker


class TestFormatting:
    """Test display formatting."""

    def test_format_empty_list(self):
        """Should handle empty list gracefully."""
        result = format_conversation_list([])
        assert "no conversations" in result.lower()

    def test_format_list(self):
        """Should format conversation list."""
        convs = [
            {
                "session_id": "abc123",
                "timestamp": "2025-01-01T12:00:00",
                "duration": "0:05:00",
                "messages": 10,
                "tokens": 500,
                "preview": "Hello Soren",
                "filepath": "/tmp/test.json",
            }
        ]
        result = format_conversation_list(convs)
        assert "abc123" in result

    def test_format_empty_search(self):
        """Should handle empty search results."""
        result = format_search_results([])
        assert "no matching" in result.lower()


class TestSessionID:
    """Test session ID generation."""

    def test_unique(self):
        """Session IDs should be unique."""
        ids = {generate_session_id() for _ in range(100)}
        assert len(ids) == 100

    def test_length(self):
        """Session IDs should be 12 characters."""
        sid = generate_session_id()
        assert len(sid) == 12

    def test_alphanumeric(self):
        """Session IDs should be hex characters."""
        sid = generate_session_id()
        assert all(c in "0123456789abcdef" for c in sid)