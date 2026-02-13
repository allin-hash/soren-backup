"""Tests for conversation resume functionality."""
import pytest
from unittest.mock import MagicMock, patch


class TestInjectResumeMessages:
    """Test full message injection."""

    def test_preserves_current_system_prompt(self):
        """Current system prompt takes precedence over prior session's."""
        current = [{"role": "system", "content": "You are Soren v2"}]
        prior = [
            {"role": "system", "content": "You are Soren v1"},
            {"role": "user", "content": "Hello"},
            {"role": "assistant", "content": "Hi there"},
        ]

        from soren_core import inject_resume_messages
        result = inject_resume_messages(prior, current)

        assert result[0]["content"] == "You are Soren v2"
        assert result[1]["content"] == "Hello"
        assert result[2]["content"] == "Hi there"
        assert len(result) == 3

    def test_handles_no_system_prompt_in_prior(self):
        """Works when prior conversation has no system prompt."""
        current = [{"role": "system", "content": "You are Soren"}]
        prior = [
            {"role": "user", "content": "Hello"},
            {"role": "assistant", "content": "Hi"},
        ]

        from soren_core import inject_resume_messages
        result = inject_resume_messages(prior, current)

        assert result[0]["role"] == "system"
        assert result[1]["content"] == "Hello"
        assert len(result) == 3

    def test_handles_empty_current_conversation(self):
        """Works when current conversation is empty."""
        from soren_core import inject_resume_messages
        result = inject_resume_messages(
            [{"role": "user", "content": "test"}],
            [],
        )
        assert result[0]["content"] == "test"

    def test_uses_prior_system_when_current_has_none(self):
        """Falls back to prior system prompt when current has none."""
        from soren_core import inject_resume_messages
        prior = [
            {"role": "system", "content": "Old system prompt"},
            {"role": "user", "content": "msg"},
        ]
        result = inject_resume_messages(prior, [])

        assert result[0]["content"] == "Old system prompt"
        assert result[1]["content"] == "msg"
        assert len(result) == 2


class TestInjectResumeSummary:
    """Test summarized injection."""

    def test_creates_context_frame(self):
        """Summary is wrapped in context markers."""
        from soren_core import inject_resume_summary
        result = inject_resume_summary(
            "We discussed X and Y",
            [{"role": "system", "content": "prompt"}],
        )

        assert len(result) == 3  # system + resume context + ack
        assert "[CONTEXT:" in result[1]["content"]
        assert "We discussed X and Y" in result[1]["content"]
        assert result[2]["role"] == "assistant"

    def test_preserves_system_prompt(self):
        """System prompt stays at position 0."""
        from soren_core import inject_resume_summary
        result = inject_resume_summary(
            "summary",
            [{"role": "system", "content": "I am Soren"}],
        )
        assert result[0]["content"] == "I am Soren"

    def test_works_without_system_prompt(self):
        """Works when current conversation has no system prompt."""
        from soren_core import inject_resume_summary
        result = inject_resume_summary("summary", [])

        assert len(result) == 2  # resume context + ack only
        assert result[0]["role"] == "user"
        assert result[1]["role"] == "assistant"


class TestHandleResume:
    """Test the command handler."""

    def test_resume_no_args_loads_latest(self):
        """'resume' with no args loads most recent conversation."""
        from soren_core import handle_resume

        mock_store = MagicMock()
        mock_store.load_latest.return_value = (
            "session-123",
            [{"role": "user", "content": "old msg"}],
            {"total_tokens": 100},
        )
        mock_ctx = MagicMock()
        mock_ctx.get_token_estimate.return_value = 1000
        mock_ctx.max_tokens = 180000
        mock_client = MagicMock()
        mock_logger = MagicMock()

        conversation = [{"role": "system", "content": "prompt"}]

        result_conv, result_id = handle_resume(
            "resume", mock_store, mock_ctx, conversation, mock_client, mock_logger,
        )

        mock_store.load_latest.assert_called_once()
        assert result_id == "session-123"

    def test_resume_with_id(self):
        """'resume abc123' loads specific conversation."""
        from soren_core import handle_resume

        mock_store = MagicMock()
        mock_store.load_by_id.return_value = (
            "abc123-full-id",
            [{"role": "user", "content": "specific msg"}],
            {"total_tokens": 200},
        )
        mock_ctx = MagicMock()
        mock_ctx.get_token_estimate.return_value = 1000
        mock_ctx.max_tokens = 180000
        mock_client = MagicMock()
        mock_logger = MagicMock()

        conversation = [{"role": "system", "content": "prompt"}]

        result_conv, result_id = handle_resume(
            "resume abc123", mock_store, mock_ctx, conversation, mock_client, mock_logger,
        )

        mock_store.load_by_id.assert_called_once_with("abc123")
        assert result_id == "abc123-full-id"

    def test_resume_not_found(self):
        """Returns original conversation when nothing found."""
        from soren_core import handle_resume

        mock_store = MagicMock()
        mock_store.load_latest.return_value = None
        mock_ctx = MagicMock()
        mock_client = MagicMock()
        mock_logger = MagicMock()

        original = [{"role": "system", "content": "prompt"}]

        result_conv, result_id = handle_resume(
            "resume", mock_store, mock_ctx, original, mock_client, mock_logger,
        )

        assert result_conv is original
        assert result_id is None

    def test_large_conversation_triggers_summarization(self):
        """Conversations exceeding 60% of context budget get summarized."""
        from soren_core import handle_resume

        mock_store = MagicMock()
        mock_store.load_latest.return_value = (
            "big-session",
            [{"role": "user", "content": "x" * 10000}] * 100,
            {"total_tokens": 999999},
        )
        mock_ctx = MagicMock()
        mock_ctx.get_token_estimate.return_value = 150000  # Exceeds 60% of 180k
        mock_ctx.max_tokens = 180000
        mock_client = MagicMock()
        mock_logger = MagicMock()

        conversation = [{"role": "system", "content": "prompt"}]

        with patch("soren_core.summarize_for_resume", return_value="Summary of big session"):
            result_conv, result_id = handle_resume(
                "resume", mock_store, mock_ctx, conversation, mock_client, mock_logger,
            )

        assert result_id == "big-session"
        # Should have used summary injection (system + context + ack = 3 messages)
        assert len(result_conv) == 3
        assert "[CONTEXT:" in result_conv[1]["content"]

    def test_small_conversation_loads_full_messages(self):
        """Conversations within budget get loaded in full."""
        from soren_core import handle_resume

        prior_msgs = [
            {"role": "user", "content": "Hello"},
            {"role": "assistant", "content": "Hi there"},
        ]

        mock_store = MagicMock()
        mock_store.load_latest.return_value = (
            "small-session",
            prior_msgs,
            {},
        )
        mock_ctx = MagicMock()
        mock_ctx.get_token_estimate.return_value = 500  # Well within budget
        mock_ctx.max_tokens = 180000
        mock_client = MagicMock()
        mock_logger = MagicMock()

        conversation = [{"role": "system", "content": "prompt"}]

        result_conv, result_id = handle_resume(
            "resume", mock_store, mock_ctx, conversation, mock_client, mock_logger,
        )

        assert result_id == "small-session"
        # system prompt + 2 prior messages
        assert len(result_conv) == 3
        assert result_conv[0]["role"] == "system"
        assert result_conv[1]["content"] == "Hello"
        assert result_conv[2]["content"] == "Hi there"

    def test_resume_logs_event(self):
        """Resume logs the RESUME event with session details."""
        from soren_core import handle_resume

        mock_store = MagicMock()
        mock_store.load_latest.return_value = (
            "logged-session",
            [{"role": "user", "content": "msg"}],
            {},
        )
        mock_ctx = MagicMock()
        mock_ctx.get_token_estimate.return_value = 100
        mock_ctx.max_tokens = 180000
        mock_client = MagicMock()
        mock_logger = MagicMock()

        conversation = [{"role": "system", "content": "prompt"}]

        handle_resume("resume", mock_store, mock_ctx, conversation, mock_client, mock_logger)

        mock_logger.log.assert_called_once_with("RESUME", {
            "session_id": "logged-session",
            "messages_loaded": 1,
            "token_estimate": 100,
            "summarized": False,
        })
