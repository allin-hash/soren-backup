"""Integration tests for Soren agent."""

import os
import sys
import json
import pytest
from unittest.mock import patch, MagicMock, PropertyMock
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from soren_config import SorenConfig, build_config
from soren_security import SecurityValidator
from soren_trust import TrustSystem
from soren_logging import SorenLogger
from soren_tools import ToolExecutor, TOOL_SCHEMAS
from soren_persistence import ConversationStore, generate_session_id
from soren_core import retry_with_backoff, is_transient_error


@pytest.fixture
def full_config(tmp_path):
    """Create a fully configured test environment."""
    prompt = tmp_path / "soren_system_prompt_v01.txt"
    prompt.write_text("You are Soren, a test agent.")

    return SorenConfig(
        base_dir=str(tmp_path),
        api_key="sk-test-key",
        system_prompt_path=str(prompt),
        conversations_dir=str(tmp_path / "conversations"),
        logs_dir=str(tmp_path / "logs"),
        trust_data_dir=str(tmp_path / "trust"),
        critical_files=["important.py"],
    )


@pytest.fixture
def full_stack(full_config):
    """Create all system components."""
    security = SecurityValidator(full_config)
    trust = TrustSystem(full_config)
    logger = SorenLogger(full_config)
    tools = ToolExecutor(full_config, security, trust, logger)
    store = ConversationStore(full_config)
    return {
        "config": full_config,
        "security": security,
        "trust": trust,
        "logger": logger,
        "tools": tools,
        "store": store,
    }


class TestRetryLogic:
    """Test retry with backoff."""

    def test_succeeds_first_try(self):
        """Should return result on first success."""
        result = retry_with_backoff(lambda: "success")
        assert result == "success"

    def test_retries_on_transient_error(self):
        """Should retry on transient errors."""
        import httpx
        call_count = 0

        def flaky():
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise httpx.ConnectError("test")
            return "recovered"

        result = retry_with_backoff(flaky, max_retries=3, initial_delay=0.01)
        assert result == "recovered"
        assert call_count == 3

    def test_raises_non_transient(self):
        """Should immediately raise non-transient errors."""
        def bad():
            raise ValueError("not transient")

        with pytest.raises(ValueError):
            retry_with_backoff(bad)

    def test_raises_after_max_retries(self):
        """Should raise after exhausting retries."""
        import httpx

        def always_fail():
            raise httpx.ConnectError("persistent failure")

        with pytest.raises(httpx.ConnectError):
            retry_with_backoff(always_fail, max_retries=2, initial_delay=0.01)


class TestTransientErrorDetection:
    """Test transient error classification."""

    def test_connect_error_is_transient(self):
        import httpx
        assert is_transient_error(httpx.ConnectError("test"))

    def test_timeout_is_transient(self):
        import httpx
        assert is_transient_error(httpx.TimeoutException("test"))

    def test_value_error_not_transient(self):
        assert not is_transient_error(ValueError("test"))

    def test_key_error_not_transient(self):
        assert not is_transient_error(KeyError("test"))


class TestEndToEndToolExecution:
    """Test complete tool execution flow."""

    def test_read_write_cycle(self, full_stack, full_config):
        """Should write a file and read it back."""
        os.environ["SOREN_TEST_MODE"] = "1"
        try:
            tools = full_stack["tools"]
            base = full_config.base_dir

            # Write
            write_result, write_error = tools.execute(
                "write_file",
                {"filepath": os.path.join(base, "test_output.txt"), "content": "hello integration"},
                1, 10,
            )
            assert not write_error
            assert "Success" in write_result

            # Read
            read_result, read_error = tools.execute(
                "read_file",
                {"filepath": os.path.join(base, "test_output.txt")},
                2, 10,
            )
            assert not read_error
            assert read_result == "hello integration"
        finally:
            del os.environ["SOREN_TEST_MODE"]

    def test_trust_grows_with_usage(self, full_stack):
        """Trust should grow as tools are used successfully."""
        tools = full_stack["tools"]
        trust = full_stack["trust"]

        initial = trust.get_confidence("get_current_time")
        for _ in range(10):
            tools.execute("get_current_time", {}, 1, 10)

        final = trust.get_confidence("get_current_time")
        assert final > initial

    def test_logging_captures_tool_chain(self, full_stack):
        """Logger should capture correlated tool events."""
        tools = full_stack["tools"]
        logger = full_stack["logger"]

        tools.execute("get_current_time", {}, 1, 10)

        # Check JSON log has entries
        with open(logger.json_path) as f:
            lines = f.readlines()

        entries = [json.loads(line) for line in lines]
        # Should have at least TOOL_CALL, TOOL_RESULT, TRUST_UPDATE
        event_types = [e["event_type"] for e in entries]
        assert "TOOL_CALL" in event_types
        assert "TOOL_RESULT" in event_types
        assert "TRUST_UPDATE" in event_types


class TestConversationResumptionFlow:
    """Test the full conversation save/resume flow."""

    def test_save_and_resume(self, full_stack):
        """Should save a conversation and resume it."""
        store = full_stack["store"]

        # Save a conversation
        conversation = [
            {"role": "user", "content": "Hello"},
            {"role": "assistant", "content": "Hi there!"},
            {"role": "user", "content": "What can you do?"},
            {"role": "assistant", "content": "I can help with many things."},
        ]
        session_id = generate_session_id()
        store.save(session_id, conversation, {
            "session_start": datetime.now().isoformat(),
            "duration": "0:01:00",
            "total_inputs": 2,
            "total_tool_calls": 0,
            "total_input_tokens": 50,
            "total_output_tokens": 30,
            "total_tokens": 80,
        })

        # Resume
        loaded = store.load_latest()
        assert loaded is not None
        loaded_id, loaded_conv, loaded_meta = loaded
        assert loaded_id == session_id
        assert len(loaded_conv) == 4
        assert loaded_conv[0]["content"] == "Hello"

    def test_search_resumed_conversation(self, full_stack):
        """Should be able to search and find saved conversations."""
        store = full_stack["store"]

        conversation = [
            {"role": "user", "content": "Tell me about machine learning algorithms"},
            {"role": "assistant", "content": "Machine learning encompasses many algorithms..."},
        ]
        store.save("ml_session", conversation, {
            "session_start": datetime.now().isoformat(),
            "total_inputs": 1,
        })

        results = store.search("machine learning")
        assert len(results) == 1
        assert results[0]["session_id"] == "ml_session"


class TestSecurityIntegration:
    """Test security across the full stack."""

    def test_blocked_write_doesnt_affect_trust(self, full_stack, full_config):
        """Blocked writes should decrease trust, not crash."""
        os.environ["SOREN_TEST_MODE"] = "1"
        try:
            tools = full_stack["tools"]
            trust = full_stack["trust"]

            # Try to write to critical file
            result, is_error = tools.execute(
                "write_file",
                {"filepath": os.path.join(full_config.base_dir, "important.py"), "content": "evil"},
                1, 10,
            )
            assert is_error
            assert "Error" in result

            # Trust should have recorded the failure
            conf = trust.get_confidence("write_file")
            # After one failure from 0.0: EMA(0.0, 0.0) * 0.5 = 0.0
            assert conf == 0.0
        finally:
            del os.environ["SOREN_TEST_MODE"]