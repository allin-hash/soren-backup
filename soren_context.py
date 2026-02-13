#!/usr/bin/env python3
"""
soren_context.py — Context window management for Soren.

Prevents context window overflow during long conversations by:
  1. Estimating token usage across the message history
  2. Detecting when usage approaches the limit
  3. Summarizing older messages via Haiku to compress history
  4. Preserving recent messages verbatim (recent context is critical)

Token estimation uses chars/3.5 as a planning heuristic. This slightly
overestimates (conservative), which is the safe direction — better to
compress a bit early than to hit the API limit.
"""

import json
from typing import Callable, List, Optional

# =============================================================================
# CONFIGURATION DEFAULTS
# =============================================================================

MAX_CONTEXT_TOKENS = 180_000        # Headroom below Claude's 200k limit
SUMMARY_TRIGGER_RATIO = 0.75        # Trigger at 75% of max = 135k tokens
MESSAGES_TO_PRESERVE = 10           # Always keep last N messages verbatim
SYSTEM_PROMPT_BUFFER = 5_000        # Reserve for system prompt tokens
SUMMARY_MODEL = "claude-haiku-4-5-20251001"  # Cost-efficient summarization


# =============================================================================
# TOKEN ESTIMATION
# =============================================================================

def estimate_tokens(text: str) -> int:
    """
    Rough token estimation from text.

    Uses chars / 3.5 which slightly overestimates for English text.
    Overestimation is the safe direction — triggers compression early
    rather than hitting the API limit.
    """
    if not text:
        return 0
    return max(1, int(len(text) / 3.5))


def _content_to_text(content) -> str:
    """
    Extract text from a message's content field.

    Handles all content shapes in the Anthropic API:
      - str: plain text message
      - list of blocks: tool_use, tool_result, text blocks
      - dict: single content block
    """
    if isinstance(content, str):
        return content

    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, dict):
                # tool_result blocks
                if block.get("type") == "tool_result":
                    parts.append(str(block.get("content", "")))
                # text blocks
                elif block.get("type") == "text":
                    parts.append(block.get("text", ""))
                # tool_use blocks (from dict form)
                elif block.get("type") == "tool_use":
                    parts.append(json.dumps(block.get("input", {})))
                else:
                    parts.append(str(block))
            elif hasattr(block, "text"):
                # TextBlock objects from the API
                parts.append(block.text)
            elif hasattr(block, "input"):
                # ToolUseBlock objects from the API
                parts.append(json.dumps(block.input))
            else:
                parts.append(str(block))
        return " ".join(parts)

    return str(content)


def estimate_messages_tokens(messages: List[dict]) -> int:
    """
    Estimate total tokens across all messages in conversation history.

    Accounts for role labels and message framing overhead (~4 tokens per message).
    """
    total = 0
    for msg in messages:
        # Role label overhead
        total += 4
        # Content tokens
        content_text = _content_to_text(msg.get("content", ""))
        total += estimate_tokens(content_text)
    return total


# =============================================================================
# SUMMARIZATION
# =============================================================================

_SUMMARY_PROMPT = """Summarize this conversation history for an AI agent that needs to continue the conversation. Preserve:

1. Key decisions made and their rationale
2. File paths mentioned and operations performed on them
3. Tool operations performed and their outcomes
4. Any commitments, plans, or next steps stated
5. The user's preferences and instructions expressed
6. Any errors encountered and how they were resolved

Be concise but complete on facts. Use bullet points. Do not editorialize.
Focus on information the agent needs to maintain coherent behavior going forward."""


def summarize_conversation(
    messages: List[dict],
    client,
    model: str = SUMMARY_MODEL,
) -> str:
    """
    Summarize older messages using a cost-efficient model.

    Args:
        messages: The messages to compress (older portion of history).
        client: An anthropic.Anthropic client instance.
        model: Model to use for summarization (default: Haiku).

    Returns:
        Summary string preserving key facts and decisions.
    """
    # Build a readable transcript of the messages to summarize
    transcript_parts = []
    for msg in messages:
        role = msg.get("role", "unknown")
        content_text = _content_to_text(msg.get("content", ""))
        # Truncate very long individual messages for summarization input
        if len(content_text) > 3000:
            content_text = content_text[:3000] + "...[truncated]"
        transcript_parts.append(f"[{role}]: {content_text}")

    transcript = "\n\n".join(transcript_parts)

    # Summarize via API call
    response = client.messages.create(
        model=model,
        max_tokens=2048,
        messages=[
            {
                "role": "user",
                "content": f"{_SUMMARY_PROMPT}\n\n---\n\nCONVERSATION TRANSCRIPT:\n\n{transcript}",
            }
        ],
    )

    # Extract text from response
    summary_parts = []
    for block in response.content:
        if hasattr(block, "text"):
            summary_parts.append(block.text)

    return "\n".join(summary_parts) if summary_parts else "(summary unavailable)"


# =============================================================================
# CONTEXT WINDOW MANAGER
# =============================================================================

class ContextWindowManager:
    """
    Manages conversation history to stay within context window limits.

    Monitors token usage and automatically compresses older messages
    when approaching the threshold, preserving recent messages verbatim.
    """

    def __init__(
        self,
        max_tokens: int = MAX_CONTEXT_TOKENS,
        trigger_ratio: float = SUMMARY_TRIGGER_RATIO,
        preserve_count: int = MESSAGES_TO_PRESERVE,
        system_prompt_buffer: int = SYSTEM_PROMPT_BUFFER,
        summary_model: str = SUMMARY_MODEL,
    ):
        self.max_tokens = max_tokens
        self.trigger_threshold = int(max_tokens * trigger_ratio)
        self.preserve_count = preserve_count
        self.system_prompt_buffer = system_prompt_buffer
        self.summary_model = summary_model
        self._compression_count = 0

    def get_token_estimate(self, messages: List[dict]) -> int:
        """Estimate tokens in the current message history."""
        return estimate_messages_tokens(messages) + self.system_prompt_buffer

    def check_and_compress(
        self,
        messages: List[dict],
        client,
        logger=None,
    ) -> List[dict]:
        """
        Check token usage and compress if above threshold.

        Args:
            messages: Current conversation history.
            client: anthropic.Anthropic client for summarization calls.
            logger: Optional SorenLogger for compression events.

        Returns:
            Messages list — either unchanged or compressed with summary.
        """
        current_tokens = self.get_token_estimate(messages)

        if current_tokens < self.trigger_threshold:
            return messages

        # Not enough messages to meaningfully split
        if len(messages) <= self.preserve_count + 1:
            return messages

        # Split: older messages to summarize, recent to preserve
        split_point = len(messages) - self.preserve_count
        to_summarize = messages[:split_point]
        to_preserve = messages[split_point:]

        # Log before compression
        if logger:
            logger.log("CONTEXT_COMPRESSION_START", {
                "total_messages": len(messages),
                "messages_to_summarize": len(to_summarize),
                "messages_to_preserve": len(to_preserve),
                "tokens_before": current_tokens,
                "trigger_threshold": self.trigger_threshold,
            })

        try:
            summary = summarize_conversation(
                to_summarize, client, model=self.summary_model,
            )
        except Exception as e:
            # Summarization failed — don't lose messages, return unchanged
            if logger:
                logger.log("CONTEXT_COMPRESSION_ERROR", {
                    "error": f"{type(e).__name__}: {e}",
                })
            print(f"  [Context compression failed: {e}. Continuing with full history.]")
            return messages

        # Build compressed message list
        summary_message = {
            "role": "user",
            "content": (
                f"[Previous conversation summary — {len(to_summarize)} messages compressed]\n\n"
                f"{summary}"
            ),
        }
        compressed = [summary_message] + to_preserve
        compressed_tokens = self.get_token_estimate(compressed)
        self._compression_count += 1

        # Log after compression
        if logger:
            logger.log("CONTEXT_COMPRESSION_DONE", {
                "tokens_before": current_tokens,
                "tokens_after": compressed_tokens,
                "tokens_saved": current_tokens - compressed_tokens,
                "compression_ratio": round(compressed_tokens / max(current_tokens, 1), 3),
                "messages_before": len(messages),
                "messages_after": len(compressed),
                "total_compressions": self._compression_count,
            })

        print(
            f"  [Context compressed: {current_tokens:,} -> {compressed_tokens:,} tokens "
            f"({len(to_summarize)} messages summarized, {len(to_preserve)} preserved)]"
        )

        return compressed

    @property
    def compression_count(self) -> int:
        """Number of compressions performed this session."""
        return self._compression_count
