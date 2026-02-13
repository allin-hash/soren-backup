#!/usr/bin/env python3
"""
Rigorous Opus 4.6 Validation Suite

Comprehensive validation of:
1. Current Soren implementation (8 areas)
2. Engine 6 proposed design (4 areas)
3. Meta-framework validation
4. Specific blind spot identification
5. Actionable recommendations

Estimated cost: ~$4-5
Estimated time: ~10-15 minutes
"""

import os
import json
from datetime import datetime
from dotenv import load_dotenv
import anthropic

load_dotenv()

class OpusValidator:
    """Rigorous validation using Opus 4.6."""

    def __init__(self):
        self.client = anthropic.Anthropic()
        self.results = {
            "timestamp": datetime.now().isoformat(),
            "validations": {},
            "total_cost_estimate": 0.0
        }

    def query_opus(self, category: str, prompt: str, temperature: float = 0) -> str:
        """Query Opus and track results."""
        print(f"\n{'='*70}")
        print(f"VALIDATING: {category}")
        print(f"{'='*70}")

        message = self.client.messages.create(
            model="claude-opus-4-6",
            max_tokens=8192,  # Allow detailed responses
            temperature=temperature,
            messages=[{"role": "user", "content": prompt}]
        )

        response = message.content[0].text

        # Track usage
        input_tokens = message.usage.input_tokens
        output_tokens = message.usage.output_tokens
        cost = (input_tokens * 15 / 1_000_000) + (output_tokens * 75 / 1_000_000)

        self.results["validations"][category] = {
            "prompt": prompt[:200] + "...",
            "response": response,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "cost": cost
        }

        self.results["total_cost_estimate"] += cost

        print(f"Tokens: {input_tokens} in, {output_tokens} out")
        print(f"Cost: ${cost:.3f}")
        print(f"\n{response[:500]}...\n")

        return response

    def validate_soren_architecture(self):
        """Validate overall Soren design."""
        prompt = """
        I built an autonomous AI agent called Soren with this architecture:

        **Core Design:**
        - Python-based conversational agent
        - Uses Claude Sonnet 4.5 as the model
        - Tool execution system (get_time, read_file, write_file)
        - Autonomous tool loop (max 10 iterations)
        - HITL (Human-in-the-loop) confirmations for dangerous operations
        - Execution logging to timestamped files
        - Conversation saving to JSON after each session
        - Error handling with exponential backoff retry

        **System Prompt:**
        - Identity: "Soren" - Sovereignty-Oriented Reasoning Engine
        - Mission: Serve user's cognitive sovereignty
        - 5 Engines: Diagnostic, Installation, Dissolution, Generation, Audit
        - Trust system (0-3 levels, starts supervised)
        - CSS (Correct Specific Specialist) - embody most specific expert
        - Anti-sycophancy enforced

        **Current capabilities:**
        - Single Python file (~650 lines)
        - SecurityValidator for file operations
        - Atomic file writes with verification
        - Type hints with optional Pydantic validation
        - 13 tests (all passing)

        **As Opus 4.6, architectural review:**

        1. What are the fundamental design flaws?
        2. What will break as this scales?
        3. What's the right architecture for an agent like this?
        4. What am I not thinking about that I should be?

        Be direct about structural issues, not just implementation details.
        """

        return self.query_opus("Soren Architecture", prompt)

    def validate_tool_system(self):
        """Validate tool execution design."""
        prompt = """
        Soren's tool execution system works like this:

        ```python
        TOOLS = [
            {"name": "get_current_time", "description": "...", "input_schema": {}},
            {"name": "read_file", "description": "...", "input_schema": {...}},
            {"name": "write_file", "description": "...", "input_schema": {...}}
        ]

        # Autonomous loop
        while iteration < MAX_ITERATIONS:
            message = client.messages.create(
                model="claude-sonnet-4-5",
                tools=TOOLS,
                messages=conversation
            )

            if message.stop_reason == "tool_use":
                # Execute all requested tools
                for block in message.content:
                    if block.type == "tool_use":
                        result = TOOL_FUNCTIONS[block.name](**block.input)
                        tool_results.append({
                            "type": "tool_result",
                            "tool_use_id": block.id,
                            "content": result
                        })

                conversation.append({"role": "user", "content": tool_results})
                # Loop continues
            else:
                # Final response, exit loop
                break

        # MAX_ITERATIONS = 10
        # If hit max, warn user
        ```

        **Questions:**

        1. What's wrong with this tool execution pattern?
        2. How should tool execution be architected?
        3. What happens when tools fail or take too long?
        4. What's missing for production use?
        5. Should tools be isolated/sandboxed?

        Focus on safety, reliability, and scalability.
        """

        return self.query_opus("Tool System", prompt)

    def validate_security_implementation(self):
        """Validate security features (we already know this needs work)."""
        prompt = """
        After your previous feedback, I understand the security implementation has
        fundamental gaps (TOCTOU, symlink attacks, blocklist fragility, etc.).

        **Specific question:**

        Given that this is a LOCAL agent for a SINGLE USER (not multi-tenant, not
        exposed to network), what's the MINIMUM viable security implementation?

        I understand the issues with:
        - Path string validation (should use file descriptors)
        - TOCTOU race conditions
        - Symlink attacks
        - Blocklist approach

        But for a personal productivity tool running locally:

        1. What's the pragmatic security baseline?
        2. What protections are genuinely critical vs. nice-to-have?
        3. Should I implement full fd-based validation, or is there a simpler
           path that's "good enough" for the threat model?
        4. What's the right incremental path from current state to production-grade?

        Balance perfectionism with pragmatism for the actual use case.
        """

        return self.query_opus("Security Pragmatics", prompt)

    def validate_hitl_system(self):
        """Validate HITL confirmation approach."""
        prompt = """
        Soren uses HITL (Human-in-the-loop) confirmations:

        ```python
        def write_file(filepath, content):
            # Security validation
            is_valid, path, error = SecurityValidator.validate_file_path(filepath)
            if not is_valid:
                return f"Error: {error}"

            # HITL confirmation
            if not confirm_dangerous_operation("FILE_WRITE", {
                "filepath": filepath,
                "content": content[:200],
                "size": len(content)
            }):
                return "Cancelled by user"

            # Atomic write
            # ...
        ```

        The confirmation shows:
        - Operation type
        - File path
        - Content preview (200 chars)
        - Whether file exists (overwrite vs create)

        User types 'y' or 'N'.

        **Questions:**

        1. Is this HITL pattern sound?
        2. What confirmation fatigue risks exist?
        3. Should some operations auto-approve at higher trust levels?
        4. What information should confirmations show?
        5. How to make this usable without being annoying?

        The goal: safety without friction as trust increases.
        """

        return self.query_opus("HITL System", prompt)

    def validate_trust_system_design(self):
        """Validate trust level progression."""
        prompt = """
        Soren has a trust system (not yet fully implemented):

        **Trust Levels:**

        Level 0 - Supervised:
        - All dangerous operations require approval
        - Soren proposes, Governor decides

        Level 1 - Monitored:
        - Routine operations proceed automatically
        - Significant decisions require approval

        Level 2 - Trusted:
        - High autonomy
        - Only irreversible actions require approval

        Level 3 - Autonomous:
        - Full autonomy within defined scope
        - Governor audits periodically, doesn't micromanage

        **Progression:**
        - Starts at Level 0
        - Earns trust through demonstrated competence
        - Can be demoted on failures
        - Governor has final authority on transitions

        **Questions:**

        1. Is this trust model sound?
        2. How should trust be earned/measured?
        3. What are the right criteria for level transitions?
        4. What operations belong at which trust level?
        5. How to prevent trust inflation (false confidence)?
        6. Should trust be global or per-operation-type?

        This is for a single-user agent, not multi-tenant.
        """

        return self.query_opus("Trust System", prompt)

    def validate_conversation_persistence(self):
        """Validate conversation saving approach."""
        prompt = """
        Soren saves full conversation history after each session:

        ```python
        def save_conversation(conversation, session_metadata):
            timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
            filename = f"conversation_{timestamp}.json"

            data = {
                "metadata": {
                    "timestamp": datetime.now().isoformat(),
                    "duration": metadata["duration"],
                    "total_tokens": metadata["total_tokens"],
                    # ... etc
                },
                "conversation": conversation  # Full messages array
            }

            with open(f"conversations/{filename}", "w") as f:
                json.dump(data, f, indent=2)
        ```

        The `conversation` array contains:
        - All user messages
        - All assistant messages (including tool_use blocks)
        - All tool results

        **Questions:**

        1. What's wrong with this approach?
        2. How should conversation state be managed?
        3. Should conversations be resumable across sessions?
        4. What about conversation search/retrieval?
        5. Privacy/security concerns with storing full history?
        6. How to handle very long conversations (token limits)?

        Goal: Enable memory/context across sessions without complexity.
        """

        return self.query_opus("Conversation Persistence", prompt)

    def validate_error_handling(self):
        """Validate error handling strategy."""
        prompt = """
        Soren's error handling:

        ```python
        # Transient errors get retried with exponential backoff
        def retry_with_backoff(func, max_retries=3, initial_delay=1.0):
            for attempt in range(max_retries + 1):
                try:
                    return func()
                except Exception as e:
                    if not is_transient_error(e):
                        raise  # Don't retry non-transient errors

                    if attempt >= max_retries:
                        raise

                    time.sleep(delay)
                    delay *= 2

        # Transient: ConnectError, Timeout, RateLimitError, InternalServerError
        # Non-transient: AuthenticationError, APIError

        # Tool execution errors are returned to the model as strings
        try:
            result = tool_function(**params)
        except Exception as e:
            result = f"Error: {str(e)}"

        # Model sees error, can adapt
        ```

        **Questions:**

        1. Is this error handling pattern sound?
        2. What errors am I not handling that I should?
        3. Should tool errors be structured differently?
        4. How to prevent error loops (model keeps retrying failing operation)?
        5. What about partial failures (some tools succeed, some fail)?
        6. Should errors be logged separately from execution logs?

        Focus on robustness and debugging capability.
        """

        return self.query_opus("Error Handling", prompt)

    def validate_logging_system(self):
        """Validate execution logging."""
        prompt = """
        Soren logs all execution to timestamped files:

        ```
        logs/soren_execution_log_2026-02-11_14-30-45.log

        [2026-02-11 14:30:45.123] TOOL_CALL
          Tool: write_file
          Iteration: 2/10
          Inputs:
            filepath: test.txt
            content: Hello world

        [2026-02-11 14:30:45.456] TOOL_RESULT
          Tool: write_file
          Result: Success: File written
          Status: success

        [2026-02-11 14:30:45.789] API_CALL
          Iteration: 3/10
          Model: claude-sonnet-4-5
          Stop Reason: end_turn

        [2026-02-11 14:30:45.890] TOKEN_USAGE
          Input tokens: 150
          Output tokens: 75
          Total this turn: 225
          Session total: 450
        ```

        **Questions:**

        1. Is this logging approach sufficient?
        2. What critical information is missing?
        3. Should logs be structured (JSON) vs human-readable?
        4. How to handle sensitive data in logs?
        5. What about log rotation/archival?
        6. Should there be separate audit logs vs debug logs?
        7. How to make logs useful for debugging vs overwhelming?

        Goal: Debuggability without log bloat.
        """

        return self.query_opus("Logging System", prompt)

    def validate_engine_6_design(self):
        """Validate proposed Engine 6 (Capability Gap Analysis)."""
        prompt = """
        Based on your previous feedback, I'm designing Engine 6 - Capability Gap
        Analysis with these components:

        **Step 0: Problem Validation** (NEW based on your feedback)
        - Before building: "Should this be built?"
        - "What's the right scope?"
        - "What alternatives exist?"
        - Potentially use Opus for this step

        **Step 1: Failure Mode Triage** (NEW)
        - High ambiguity/novelty/coupling → Route to Opus
        - Well-understood patterns → Continue with loop
        - Decision criteria documented

        **Step 2: Build**
        - Sonnet/Soren implements the feature

        **Step 3: Structured Gap Analysis** (IMPROVED)
        Not one question but multiple specific prompts:
        - "What error handling is missing?"
        - "What security implications exist?"
        - "What assumptions are fragile?"
        - "What breaks at 10x scale?"
        - "What edge cases weren't considered?"

        **Step 4: Human Review & Selection**
        - Governor reviews gaps
        - Selects high-impact items to implement

        **Step 5: Implementation**
        - Max 3 iterations
        - Stop criteria to prevent over-engineering

        **Step 6: Validation** (NEW)
        - Every 5th feature: actual Opus comparison
        - Track what Opus found that gap analysis missed
        - Build blind spot taxonomy

        **Step 7: Measurement** (NEW)
        - Cost tracking (API $)
        - Time tracking (developer hours)
        - Quality metrics
        - Rework rate

        **Trust Level Integration:**
        - Level 0: Manual trigger only
        - Level 1: Suggest after major work
        - Level 2: Auto-run, implement critical (⭐⭐⭐⭐⭐)
        - Level 3: Auto-run, implement up to high (⭐⭐⭐⭐)

        **Marked as v0.1 (Hypothesis) until validated.**

        **Your assessment:**

        1. Does this design address your previous feedback?
        2. What's still missing or wrong?
        3. Is Step 0 the right approach?
        4. How to make validation (Step 6) practical?
        5. What metrics should Step 7 actually track?
        6. Will this actually improve over time, or just add complexity?
        7. What's the MVP version of this (minimal viable Engine 6)?

        Be brutally honest about whether this is sound or I'm over-engineering.
        """

        return self.query_opus("Engine 6 Design", prompt, temperature=0.3)

    def validate_blind_spot_identification(self):
        """Ask Opus to explicitly identify blind spots."""
        prompt = """
        Based on our previous interactions, you identified several areas where
        Sonnet's gap analysis failed:

        - TOCTOU race conditions (I validated strings, not file descriptors)
        - Blocklist approach (I tried to enumerate bad patterns)
        - Self-referential validity (I can't see my own blind spots)

        **Direct question:**

        For an agent like Soren that uses Sonnet to analyze its own work,
        what are the CATEGORIES of blind spots that will persistently appear?

        Not specific technical issues, but CLASSES of things Sonnet
        systematically misses.

        For example:
        - "Validates representations, not reality"
        - "Optimizes local decisions, misses system-wide coherence"
        - "Follows patterns confidently even when pattern is wrong"

        **Give me the taxonomy of blind spots.**

        This will become the foundation for:
        1. Structuring Step 3 prompts to address each category
        2. Knowing when to route directly to Opus (Step 1 triage)
        3. Measuring validation accuracy (Step 6)

        Be as specific and actionable as possible.
        """

        return self.query_opus("Blind Spot Taxonomy", prompt, temperature=0.3)

    def validate_implementation_priorities(self):
        """Get Opus's recommendation on what to build first."""
        prompt = """
        Given everything we've discussed, I need to prioritize what to build next.

        **Current state:**
        - Soren works (basic conversation, tools, logging)
        - Security needs improvement (TOCTOU, fd-based validation, etc.)
        - Engine 6 is designed but not implemented
        - Validation framework is conceptual

        **Possible priorities:**

        A) Fix security implementation first (fd-based validation, locking, etc.)
        B) Implement Engine 6 v0.1 with current security (iterate later)
        C) Build trust system first (enables progressive autonomy)
        D) Add conversation resumption (context across sessions)
        E) Implement measurement/validation infrastructure (before Engine 6)
        F) Something else entirely

        **Your recommendation:**

        1. What's the right build order?
        2. What's the MVP for each component?
        3. What can be deferred?
        4. What dependencies exist (what must come before what)?
        5. What's the critical path to a production-grade agent?

        Assume:
        - Single user, local machine (not multi-tenant)
        - Goal: Reliable, trustworthy, progressively autonomous agent
        - Willing to iterate, not seeking perfection upfront

        Give me a practical roadmap, not a theoretical ideal.
        """

        return self.query_opus("Implementation Priorities", prompt, temperature=0.3)

    def save_results(self):
        """Save all validation results."""
        timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        filename = f"rigorous_validation_{timestamp}.json"

        with open(filename, "w") as f:
            json.dump(self.results, f, indent=2, default=str)

        print(f"\n{'='*70}")
        print(f"VALIDATION COMPLETE")
        print(f"{'='*70}")
        print(f"Results saved: {filename}")
        print(f"Total cost: ${self.results['total_cost_estimate']:.2f}")
        print(f"{'='*70}\n")

        return filename

    def run_full_validation(self):
        """Execute complete rigorous validation."""
        print("="*70)
        print("RIGOROUS OPUS 4.6 VALIDATION")
        print("Comprehensive analysis before Engine 6 implementation")
        print("="*70)
        print()

        confirm = input("This will cost ~$4-5. Proceed? (yes/no): ").strip().lower()
        if confirm != 'yes':
            print("Cancelled.")
            return None

        print("\nStarting validation suite...\n")

        # Execute all validations
        validations = [
            ("1/11", self.validate_soren_architecture),
            ("2/11", self.validate_tool_system),
            ("3/11", self.validate_security_implementation),
            ("4/11", self.validate_hitl_system),
            ("5/11", self.validate_trust_system_design),
            ("6/11", self.validate_conversation_persistence),
            ("7/11", self.validate_error_handling),
            ("8/11", self.validate_logging_system),
            ("9/11", self.validate_engine_6_design),
            ("10/11", self.validate_blind_spot_identification),
            ("11/11", self.validate_implementation_priorities),
        ]

        for progress, validation_func in validations:
            print(f"\n[{progress}] Running: {validation_func.__name__}")
            validation_func()
            import time
            time.sleep(1)  # Rate limiting courtesy

        # Save and return
        return self.save_results()

def main():
    """Run rigorous validation."""
    validator = OpusValidator()
    results_file = validator.run_full_validation()

    if results_file:
        print("\nValidation complete!")
        print(f"\nReview results: {results_file}")
        print("\nNext: Analyze results and build Engine 6 v0.1 with Opus's guidance.")

if __name__ == "__main__":
    main()
