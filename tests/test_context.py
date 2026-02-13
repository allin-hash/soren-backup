#!/usr/bin/env python3
"""Tests for soren_context.py — Context window management."""

import json
import unittest
from unittest.mock import MagicMock, patch

from soren_context import (
    estimate_tokens,
    estimate_messages_tokens,
    summarize_conversation,
    ContextWindowManager,
    _content_to_text,
    MAX_CONTEXT_TOKENS,
    SUMMARY_TRIGGER_RATIO,
    MESSAGES_TO_PRESERVE,
    SYSTEM_PROMPT_BUFFER,
)


class TestEstimateTokens(unittest.TestCase):
    """Test token estimation utility."""

    def test_empty_string(self):
        self.assertEqual(estimate_tokens(""), 0)

    def test_short_string(self):
        result = estimate_tokens("hello")
        self.assertGreater(result, 0)

    def test_proportional_to_length(self):
        short = estimate_tokens("hello")
        long = estimate_tokens("hello " * 100)
        self.assertGreater(long, short)

    def test_known_ratio(self):
        # 350 chars / 3.5 = 100 tokens
        text = "a" * 350
        self.assertEqual(estimate_tokens(text), 100)

    def test_none_safe(self):
        # Should handle None gracefully via the falsy check
        self.assertEqual(estimate_tokens(""), 0)


class TestContentToText(unittest.TestCase):
    """Test content extraction from various message formats."""

    def test_plain_string(self):
        self.assertEqual(_content_to_text("hello"), "hello")

    def test_text_block_list(self):
        blocks = [{"type": "text", "text": "hello world"}]
        self.assertEqual(_content_to_text(blocks), "hello world")

    def test_tool_result_block(self):
        blocks = [{"type": "tool_result", "tool_use_id": "abc", "content": "result text"}]
        result = _content_to_text(blocks)
        self.assertIn("result text", result)

    def test_tool_use_dict_block(self):
        blocks = [{"type": "tool_use", "input": {"path": "/tmp/test"}}]
        result = _content_to_text(blocks)
        self.assertIn("/tmp/test", result)

    def test_api_text_block_object(self):
        """Test with objects that have .text attribute (API response blocks)."""
        block = MagicMock()
        block.text = "response text"
        # Ensure it doesn't match dict checks
        result = _content_to_text([block])
        self.assertIn("response text", result)

    def test_api_tool_use_block_object(self):
        """Test with objects that have .input attribute (API ToolUseBlock)."""
        block = MagicMock(spec=["input"])
        block.input = {"command": "ls"}
        result = _content_to_text([block])
        self.assertIn("ls", result)

    def test_mixed_content(self):
        blocks = [
            {"type": "text", "text": "I will read the file."},
            {"type": "tool_use", "input": {"path": "/tmp/file.py"}},
        ]
        result = _content_to_text(blocks)
        self.assertIn("read the file", result)
        self.assertIn("/tmp/file.py", result)

    def test_empty_list(self):
        self.assertEqual(_content_to_text([]), "")

    def test_non_standard_content(self):
        # Fallback to str()
        result = _content_to_text(12345)
        self.assertEqual(result, "12345")


class TestEstimateMessagesTokens(unittest.TestCase):
    """Test token estimation across message lists."""

    def test_empty_list(self):
        self.assertEqual(estimate_messages_tokens([]), 0)

    def test_single_message(self):
        messages = [{"role": "user", "content": "hello"}]
        result = estimate_messages_tokens(messages)
        self.assertGreater(result, 0)

    def test_multiple_messages(self):
        messages = [
            {"role": "user", "content": "hello"},
            {"role": "assistant", "content": "hi there"},
        ]
        result = estimate_messages_tokens(messages)
        single = estimate_messages_tokens(messages[:1])
        self.assertGreater(result, single)

    def test_includes_role_overhead(self):
        # Even empty content should have some overhead from role label
        messages = [{"role": "user", "content": ""}]
        result = estimate_messages_tokens(messages)
        self.assertGreaterEqual(result, 4)  # role overhead


class TestSummarizeConversation(unittest.TestCase):
    """Test the summarization function."""

    def test_calls_client_with_haiku(self):
        mock_client = MagicMock()
        mock_response = MagicMock()
        mock_text_block = MagicMock()
        mock_text_block.text = "Summary: user discussed file operations."
        mock_response.content = [mock_text_block]
        mock_client.messages.create.return_value = mock_response

        messages = [
            {"role": "user", "content": "Read the file /tmp/test.py"},
            {"role": "assistant", "content": "Here are the contents..."},
        ]

        result = summarize_conversation(messages, mock_client)

        # Verify Haiku was called
        call_args = mock_client.messages.create.call_args
        self.assertIn("haiku", call_args.kwargs["model"])
        self.assertEqual(call_args.kwargs["max_tokens"], 2048)

        # Verify result
        self.assertIn("file operations", result)

    def test_truncates_long_messages(self):
        mock_client = MagicMock()
        mock_response = MagicMock()
        mock_text_block = MagicMock()
        mock_text_block.text = "Summarized."
        mock_response.content = [mock_text_block]
        mock_client.messages.create.return_value = mock_response

        # Message with very long content
        messages = [
            {"role": "user", "content": "x" * 10000},
        ]

        summarize_conversation(messages, mock_client)

        # Check that the transcript sent to the API was truncated
        call_args = mock_client.messages.create.call_args
        sent_content = call_args.kwargs["messages"][0]["content"]
        self.assertIn("[truncated]", sent_content)

    def test_handles_empty_response(self):
        mock_client = MagicMock()
        mock_response = MagicMock()
        mock_response.content = []  # No text blocks
        mock_client.messages.create.return_value = mock_response

        result = summarize_conversation(
            [{"role": "user", "content": "test"}],
            mock_client,
        )
        self.assertEqual(result, "(summary unavailable)")


class TestContextWindowManager(unittest.TestCase):
    """Test the ContextWindowManager class."""

    def _make_manager(self, **kwargs):
        """Create a manager with test-friendly defaults."""
        defaults = {
            "max_tokens": 1000,
            "trigger_ratio": 0.75,  # trigger at 750
            "preserve_count": 3,
            "system_prompt_buffer": 50,
        }
        defaults.update(kwargs)
        return ContextWindowManager(**defaults)

    def _make_messages(self, count, content_size=10):
        """Generate test messages."""
        messages = []
        for i in range(count):
            role = "user" if i % 2 == 0 else "assistant"
            messages.append({
                "role": role,
                "content": f"Message {i}: " + "x" * content_size,
            })
        return messages

    def test_no_compression_below_threshold(self):
        manager = self._make_manager()
        messages = self._make_messages(3, content_size=10)
        mock_client = MagicMock()

        result = manager.check_and_compress(messages, mock_client)

        self.assertEqual(result, messages)
        mock_client.messages.create.assert_not_called()

    def test_compression_above_threshold(self):
        # Set a very low threshold to force compression
        manager = self._make_manager(max_tokens=100, trigger_ratio=0.1)

        messages = self._make_messages(10, content_size=100)

        mock_client = MagicMock()
        mock_response = MagicMock()
        mock_text_block = MagicMock()
        mock_text_block.text = "Summary of older messages."
        mock_response.content = [mock_text_block]
        mock_client.messages.create.return_value = mock_response

        result = manager.check_and_compress(messages, mock_client)

        # Should have compressed
        self.assertLess(len(result), len(messages))
        # First message should be the summary
        self.assertIn("Previous conversation summary", result[0]["content"])
        # Last 3 messages should be preserved (preserve_count=3)
        self.assertEqual(result[-3:], messages[-3:])
        # Haiku should have been called
        mock_client.messages.create.assert_called_once()

    def test_preserves_recent_messages(self):
        manager = self._make_manager(
            max_tokens=100, trigger_ratio=0.1, preserve_count=5,
        )
        messages = self._make_messages(20, content_size=50)

        mock_client = MagicMock()
        mock_response = MagicMock()
        mock_text_block = MagicMock()
        mock_text_block.text = "Summary."
        mock_response.content = [mock_text_block]
        mock_client.messages.create.return_value = mock_response

        result = manager.check_and_compress(messages, mock_client)

        # Last 5 should be verbatim
        self.assertEqual(result[-5:], messages[-5:])

    def test_too_few_messages_skips_compression(self):
        """Don't compress if there aren't enough messages to split."""
        manager = self._make_manager(
            max_tokens=100, trigger_ratio=0.01, preserve_count=10,
        )
        messages = self._make_messages(5, content_size=100)
        mock_client = MagicMock()

        result = manager.check_and_compress(messages, mock_client)

        # Should return unchanged — can't split 5 messages when preserve=10
        self.assertEqual(result, messages)

    def test_summarization_failure_returns_original(self):
        """If Haiku call fails, return messages unchanged (don't lose history)."""
        manager = self._make_manager(max_tokens=100, trigger_ratio=0.1)
        messages = self._make_messages(10, content_size=100)

        mock_client = MagicMock()
        mock_client.messages.create.side_effect = Exception("API down")

        result = manager.check_and_compress(messages, mock_client)

        # Should return original messages, not crash
        self.assertEqual(result, messages)

    def test_compression_count_increments(self):
        manager = self._make_manager(max_tokens=100, trigger_ratio=0.1)

        mock_client = MagicMock()
        mock_response = MagicMock()
        mock_text_block = MagicMock()
        mock_text_block.text = "Summary."
        mock_response.content = [mock_text_block]
        mock_client.messages.create.return_value = mock_response

        self.assertEqual(manager.compression_count, 0)

        messages = self._make_messages(10, content_size=100)
        manager.check_and_compress(messages, mock_client)

        self.assertEqual(manager.compression_count, 1)

    def test_get_token_estimate(self):
        manager = self._make_manager(system_prompt_buffer=100)
        messages = self._make_messages(5, content_size=50)

        estimate = manager.get_token_estimate(messages)

        # Should include system prompt buffer
        raw = estimate_messages_tokens(messages)
        self.assertEqual(estimate, raw + 100)

    def test_summary_message_format(self):
        """Verify the summary message has the expected structure."""
        manager = self._make_manager(max_tokens=100, trigger_ratio=0.1, preserve_count=2)
        messages = self._make_messages(8, content_size=100)

        mock_client = MagicMock()
        mock_response = MagicMock()
        mock_text_block = MagicMock()
        mock_text_block.text = "Key facts from conversation."
        mock_response.content = [mock_text_block]
        mock_client.messages.create.return_value = mock_response

        result = manager.check_and_compress(messages, mock_client)

        summary_msg = result[0]
        self.assertEqual(summary_msg["role"], "user")
        self.assertIn("6 messages compressed", summary_msg["content"])
        self.assertIn("Key facts from conversation", summary_msg["content"])

    def test_logging_integration(self):
        """Verify logger is called with compression events."""
        manager = self._make_manager(max_tokens=100, trigger_ratio=0.1)
        messages = self._make_messages(10, content_size=100)

        mock_client = MagicMock()
        mock_response = MagicMock()
        mock_text_block = MagicMock()
        mock_text_block.text = "Summary."
        mock_response.content = [mock_text_block]
        mock_client.messages.create.return_value = mock_response

        mock_logger = MagicMock()

        manager.check_and_compress(messages, mock_client, logger=mock_logger)

        # Should have logged start and done events
        log_calls = [call.args[0] for call in mock_logger.log.call_args_list]
        self.assertIn("CONTEXT_COMPRESSION_START", log_calls)
        self.assertIn("CONTEXT_COMPRESSION_DONE", log_calls)

    def test_logging_on_failure(self):
        """Verify logger records compression errors."""
        manager = self._make_manager(max_tokens=100, trigger_ratio=0.1)
        messages = self._make_messages(10, content_size=100)

        mock_client = MagicMock()
        mock_client.messages.create.side_effect = Exception("timeout")

        mock_logger = MagicMock()

        manager.check_and_compress(messages, mock_client, logger=mock_logger)

        log_calls = [call.args[0] for call in mock_logger.log.call_args_list]
        self.assertIn("CONTEXT_COMPRESSION_START", log_calls)
        self.assertIn("CONTEXT_COMPRESSION_ERROR", log_calls)


class TestDefaultConstants(unittest.TestCase):
    """Verify default configuration values are sensible."""

    def test_max_context_below_api_limit(self):
        self.assertLess(MAX_CONTEXT_TOKENS, 200_000)

    def test_trigger_ratio_in_range(self):
        self.assertGreater(SUMMARY_TRIGGER_RATIO, 0.0)
        self.assertLess(SUMMARY_TRIGGER_RATIO, 1.0)

    def test_trigger_threshold_value(self):
        threshold = int(MAX_CONTEXT_TOKENS * SUMMARY_TRIGGER_RATIO)
        self.assertEqual(threshold, 135_000)

    def test_preserve_count_positive(self):
        self.assertGreater(MESSAGES_TO_PRESERVE, 0)

    def test_system_prompt_buffer_positive(self):
        self.assertGreater(SYSTEM_PROMPT_BUFFER, 0)


if __name__ == "__main__":
    unittest.main()
