#!/usr/bin/env python3
"""
soren_core.py — Main entry point for Soren agent.

Orchestrates:
  - Configuration loading
  - System prompt loading
  - Conversation loop with tool execution
  - Conversation resumption
  - Session management
  - Error handling with retry logic
"""

import os
import sys
import time
import threading
import select
from datetime import datetime
from typing import Any, Callable, List, Optional

import anthropic
import httpx

from soren_config import SorenConfig, build_config
from soren_security import SecurityValidator
from soren_trust import TrustSystem
from soren_logging import SorenLogger, Timer
from soren_tools import ToolExecutor, TOOL_SCHEMAS
from soren_persistence import (
    ConversationStore,
    generate_session_id,
    format_conversation_list,
    format_search_results,
)
from soren_engine6 import Engine6
from soren_context import ContextWindowManager
from soren_tasks import (
    Task, TaskPlanner, TaskExecutor,
    generate_task_id, load_task_from_file,
    TaskStatus
)
from soren_css import CSSPolicyEngine
from soren_policy_feedback import PolicyFeedbackLoop, ExecutionRecord
from soren_tribunal import CSSTribunal, TribunalCase, SpecialistProposal


# =============================================================================
# RETRY LOGIC
# =============================================================================

def is_transient_error(exception: Exception) -> bool:
    """Determine if an error is likely transient and worth retrying."""
    transient_types = (
        httpx.ConnectError,
        httpx.TimeoutException,
        httpx.ReadTimeout,
        httpx.WriteTimeout,
        httpx.PoolTimeout,
        anthropic.RateLimitError,
        anthropic.InternalServerError,
        anthropic.APIConnectionError,
    )
    return isinstance(exception, transient_types)


def retry_with_backoff(
    func: Callable,
    max_retries: int = 3,
    initial_delay: float = 1.0,
) -> Any:
    """
    Execute a function with exponential backoff retry logic.

    BUG FIX: Original code never initialized `delay` variable.
    Now properly initializes delay = initial_delay.
    """
    delay = initial_delay  # FIX: was missing in original
    last_exception = None

    for attempt in range(max_retries + 1):
        try:
            return func()
        except Exception as e:
            last_exception = e

            if not is_transient_error(e):
                raise

            if attempt >= max_retries:
                raise

            # User-friendly retry message
            if isinstance(e, anthropic.RateLimitError):
                error_type = "Rate limit"
            elif isinstance(e, (httpx.ConnectError, anthropic.APIConnectionError)):
                error_type = "Connection error"
            elif isinstance(e, (httpx.TimeoutException,)):
                error_type = "Timeout"
            elif isinstance(e, anthropic.InternalServerError):
                error_type = "Server error"
            else:
                error_type = "Error"

            print(f"  [{error_type}] Attempt {attempt + 1}/{max_retries + 1} failed. "
                  f"Retrying in {delay:.1f}s...")
            time.sleep(delay)
            delay *= 2  # Exponential backoff

    raise last_exception  # Should never reach here, but safety net


# =============================================================================
# HALT MONITOR (for interrupting autonomous execution)
# =============================================================================

class HaltMonitor:
    """
    Thread-safe halt mechanism for interrupting autonomous tool execution.

    Allows Governor to type 'halt' during multi-step tool chains to immediately
    stop execution and return control.
    """

    def __init__(self):
        self._halt_flag = threading.Event()
        self._lock = threading.Lock()
        self._halt_reason = None

    def request_halt(self, reason: str = "User requested halt"):
        """Signal that execution should halt."""
        with self._lock:
            self._halt_reason = reason
        self._halt_flag.set()

    def should_halt(self) -> bool:
        """Check if halt has been requested."""
        return self._halt_flag.is_set()

    def get_halt_reason(self) -> Optional[str]:
        """Get the reason for halt (if halted)."""
        with self._lock:
            return self._halt_reason

    def clear(self):
        """Clear halt flag (resume normal operation)."""
        with self._lock:
            self._halt_reason = None
        self._halt_flag.clear()


class InputMonitor:
    """
    Background thread that monitors stdin for 'halt' command during execution.

    This enables true interrupt capability - Governor can type 'halt' while
    autonomous tools are executing, not just before execution starts.

    Platform support: Unix/Linux/macOS (uses select module)
    """

    def __init__(self, halt_monitor: HaltMonitor):
        self.halt_monitor = halt_monitor
        self._stop_flag = threading.Event()
        self._thread = None
        self._is_monitoring = False

    def start_monitoring(self):
        """Start background monitoring thread."""
        if self._is_monitoring:
            return  # Already monitoring

        self._stop_flag.clear()
        self._is_monitoring = True
        self._thread = threading.Thread(target=self._monitor_loop, daemon=True)
        self._thread.start()

        # Brief message to user (only once per session)
        if not hasattr(self, '_first_message_shown'):
            print("  [Type 'halt' during execution to stop]\n")
            self._first_message_shown = True

    def stop_monitoring(self):
        """Stop background monitoring thread."""
        if not self._is_monitoring:
            return

        self._stop_flag.set()
        self._is_monitoring = False
        if self._thread:
            self._thread.join(timeout=0.5)

    def _monitor_loop(self):
        """Background thread loop - monitors stdin for 'halt' command."""
        while not self._stop_flag.is_set():
            try:
                # Use select to check if input is available (non-blocking)
                # Only works on Unix/Linux/macOS
                if hasattr(select, 'select'):
                    ready, _, _ = select.select([sys.stdin], [], [], 0.1)
                    if ready:
                        line = sys.stdin.readline().strip().lower()
                        if line == "halt":
                            self.halt_monitor.request_halt(
                                "Governor typed 'halt' during execution"
                            )
                            print("\n🛑 Halt command received. Stopping at next checkpoint...")
                            return  # Exit monitoring
                else:
                    # Fallback for platforms without select (Windows)
                    # Just sleep and let normal input handling work
                    time.sleep(0.1)

            except Exception:
                # Silently ignore errors in background thread
                # (e.g., stdin not available, select interrupted)
                time.sleep(0.1)


# =============================================================================
# SYSTEM PROMPT LOADING
# =============================================================================

def load_system_prompt(path: str) -> str:
    """Load system prompt from file."""
    try:
        with open(path, "r") as f:
            return f.read().strip()
    except FileNotFoundError:
        print(f"Error: System prompt not found at {path}")
        sys.exit(1)


# =============================================================================
# CLI ACTIONS (non-chat)
# =============================================================================

def handle_list(config: SorenConfig):
    """Handle --list command."""
    store = ConversationStore(config)
    conversations = store.list_recent(config.list_count)
    print(format_conversation_list(conversations))


def handle_search(config: SorenConfig):
    """Handle --search command."""
    store = ConversationStore(config)
    results = store.search(config.search_query)
    print(format_search_results(results))


def handle_audit(args: str, log_dir: str = "logs") -> str:
    """Handle the audit command. Parse recent logs and display structured analysis.

    Args:
        args: Optional arguments — a number (last N sessions), "today", "all",
              or empty (default: last 5 sessions).
        log_dir: Path to logs directory.

    Returns:
        Formatted audit report string.
    """
    from soren_audit import AuditReader, generate_audit_report

    try:
        # Validate args before doing any I/O
        args = args.strip().lower()
        valid_args = args == "" or args == "today" or args == "all" or args.isdigit()
        if not valid_args:
            return (
                f"Unknown audit argument: '{args}'\n"
                "Usage: audit [N|today|all]\n"
                "  audit       — last 5 sessions\n"
                "  audit 3     — last 3 sessions\n"
                "  audit today — today's sessions only\n"
                "  audit all   — all sessions"
            )

        if not os.path.isdir(log_dir):
            return f"No logs found in {log_dir}/"

        reader = AuditReader(log_dir)

        # Get all recent sessions (wide window — we filter below)
        all_sessions = reader.get_sessions(days=365)

        if not all_sessions:
            jsonl_count = len([f for f in os.listdir(log_dir)
                              if f.endswith(".jsonl") or f.endswith(".log")])
            if jsonl_count > 0:
                return "Found log files but no parseable sessions."
            return f"No logs found in {log_dir}/"

        # Apply filter
        if args == "today":
            today_str = datetime.now().strftime("%Y-%m-%d")
            sessions = [s for s in all_sessions if s.start_time.startswith(today_str)]
            title = "SOREN AUDIT REPORT (today)"
        elif args == "all":
            sessions = all_sessions
            title = "SOREN AUDIT REPORT (all)"
        elif args.isdigit():
            n = int(args)
            sessions = all_sessions[-n:]
            title = f"SOREN AUDIT REPORT (last {n})"
        else:
            sessions = all_sessions[-5:]
            title = "SOREN AUDIT REPORT (last 5)"

        if not sessions:
            return "No sessions match the filter."

        return generate_audit_report(sessions, title=title)

    except Exception as e:
        return f"Audit error: {type(e).__name__}: {e}"


def handle_task(
    user_input: str,
    client: anthropic.Anthropic,
    config: SorenConfig,
    tools: ToolExecutor,
    trust: TrustSystem,
    halt_monitor: HaltMonitor,
    logger: SorenLogger,
    css_policy: CSSPolicyEngine,
    tribunal: CSSTribunal,
    policy_feedback: PolicyFeedbackLoop,
) -> str:
    """
    Handle autonomous task execution.

    Usage:
        task <description>       — Execute task from description
        task file <path>         — Execute task from file

    Returns formatted status report.
    """
    try:
        # Parse command
        parts = user_input.strip().split(maxsplit=2)

        if len(parts) < 2:
            return (
                "Usage:\n"
                "  task <description>    — Execute task from description\n"
                "  task file <path>      — Execute task from file\n"
                "\n"
                "Example:\n"
                '  task Create a file called hello.txt containing "Hello from Soren"'
            )

        # Get goal
        if parts[1] == "file":
            if len(parts) < 3:
                return "Error: task file requires a file path"
            task_file_path = parts[2]
            try:
                goal = load_task_from_file(task_file_path)
                print(f"\n📋 Loaded task from: {task_file_path}")
                print(f"   Goal: {goal}\n")
            except ValueError as e:
                return f"Error loading task file: {e}"
        else:
            # Rest of input is the goal
            goal = " ".join(parts[1:])

        # Create task
        task_id = generate_task_id()
        task = Task(task_id=task_id, goal=goal)

        print(f"🎯 Task ID: {task_id}")
        print(f"   Goal: {goal}\n")

        # Generate plan
        print("📝 Generating execution plan...")
        planner = TaskPlanner(client, config.model, TOOL_SCHEMAS)

        try:
            task.plan = planner.generate_plan(goal)
            print(f"   ✓ Generated plan with {len(task.plan)} steps\n")

            # Show plan to Governor
            print("EXECUTION PLAN:")
            for step in task.plan:
                print(f"  Step {step.step_number}: {step.description}")
                for tool_call in step.tool_calls:
                    tool_name = tool_call.get("tool", "unknown")
                    print(f"    → {tool_name}")
                print(f"    Verify: {step.verification}")
            print()

        except ValueError as e:
            return f"❌ Planning failed: {e}"

        # Tribunal preflight: compare execution strategies before acting.
        try:
            estimated_step_cost = float(len(task.plan))
            plan_confidence = max(0.35, 1.0 - (estimated_step_cost / 30.0))
            standard = SpecialistProposal(
                specialist_id="executor_standard",
                action_plan="Execute generated plan with standard verification",
                assumptions=["Plan is valid JSON", "Tools are available"],
                evidence=["plan_generated", f"steps={len(task.plan)}"],
                confidence=plan_confidence,
                risk=0.22 if len(task.plan) <= 4 else 0.35,
                reversibility=0.70,
                time_cost=estimated_step_cost,
                strategic_fit=0.80,
                consequential=any(
                    tc.get("tool") in ("delete_file", "shell_command")
                    for step in task.plan for tc in step.tool_calls
                ),
            )
            conservative = SpecialistProposal(
                specialist_id="executor_conservative",
                action_plan="Execute plan with increased checkpoints and strict escalation",
                assumptions=["Governor prefers tighter oversight under uncertainty"],
                evidence=["plan_generated", "strict_mode_available"],
                confidence=min(0.95, plan_confidence + 0.05),
                risk=max(0.05, standard.risk - 0.08),
                reversibility=0.85,
                time_cost=estimated_step_cost + 1.0,
                strategic_fit=0.78,
                consequential=standard.consequential,
            )
            ruling = tribunal.adjudicate(
                TribunalCase(
                    case_id=task_id,
                    goal=goal,
                    proposals=[standard, conservative],
                )
            )
            task.uncertainty_band = ruling.confidence_band
            logger.log("TRIBUNAL_RULING", {
                "task_id": task_id,
                "selected_specialist": ruling.selected_specialist_id,
                "requires_governor_approval": ruling.requires_governor_approval,
                "confidence_band": ruling.confidence_band,
                "axis_scores": ruling.axis_scores,
            })
        except Exception as e:
            logger.log("ERROR", {
                "error_type": "TRIBUNAL_ERROR",
                "message": str(e),
            })

        # Confirm execution
        print("⚠️  This will execute the plan above. Governor can type 'halt' during execution.")
        confirmation = input("Proceed? (yes/no): ").strip().lower()

        if confirmation not in ("yes", "y"):
            print("\n🛑 Task cancelled by Governor\n")
            return "Task cancelled"

        # Execute task
        print("\n▶️  Executing task...\n")

        def confirm_callback(operation: str, args: dict) -> bool:
            """Confirmation callback for HITL during task execution"""
            print(f"\n⚠️  Task requires confirmation:")
            print(f"   Operation: {operation}")
            print(f"   Arguments: {args}")
            response = input("Allow? (yes/no): ").strip().lower()
            return response in ("yes", "y")

        executor = TaskExecutor(
            client=client,
            model=config.model,
            tool_executor=tools,
            trust_system=trust,
            confirm_callback=confirm_callback,
            halt_check=halt_monitor.should_halt,
            css_policy=css_policy,
        )

        task = executor.execute_task(task)

        # Report results
        print("\n" + "=" * 60)
        if task.status == TaskStatus.COMPLETED:
            print("✅ TASK COMPLETED")
            print(f"\n   Task ID: {task.task_id}")
            print(f"   Steps: {len(task.plan)}")
            print(f"\n   Results:")
            for i, result in enumerate(task.results, 1):
                print(f"     {i}. {result}")
        elif task.status == TaskStatus.HALTED:
            print("🛑 TASK HALTED")
            print(f"\n   Task ID: {task.task_id}")
            print(f"   Reason: {task.error}")
            print(f"   Completed steps: {sum(1 for s in task.plan if s.status.value == 'completed')}/{len(task.plan)}")
        elif task.status == TaskStatus.FAILED:
            print("❌ TASK FAILED")
            print(f"\n   Task ID: {task.task_id}")
            print(f"   Error: {task.error}")
            print(f"   Completed steps: {sum(1 for s in task.plan if s.status.value == 'completed')}/{len(task.plan)}")
        print("=" * 60 + "\n")

        # Log task execution
        logger.log("TASK_EXECUTION", {
            "task_id": task.task_id,
            "goal": task.goal,
            "status": task.status.value,
            "steps_total": len(task.plan),
            "steps_completed": sum(1 for s in task.plan if s.status.value == "completed"),
        })

        # Feed execution outcome into bounded policy feedback loop.
        try:
            failure_class = next(
                (s.failure_class for s in task.plan if s.failure_class),
                None,
            )
            record = ExecutionRecord(
                task_id=task.task_id,
                success=(task.status == TaskStatus.COMPLETED),
                governor_override=task.governor_override_count > 0,
                uncertainty_band=task.uncertainty_band,
                failure_class=failure_class,
                domain="task_execution",
                timestamp=datetime.now().isoformat(),
            )
            policy_feedback.record_execution(record)
            proposal = policy_feedback.propose_from_recent_records()
            if proposal:
                logger.log("POLICY_PATCH_PROPOSAL", {
                    "proposal_id": proposal.proposal_id,
                    "changes": proposal.changes,
                    "risk": proposal.risk,
                    "rationale": proposal.rationale,
                    "requires_governor_approval": proposal.requires_governor_approval,
                })
        except Exception as e:
            logger.log("ERROR", {
                "error_type": "POLICY_FEEDBACK_ERROR",
                "message": str(e),
            })

        return f"Task {task.status.value}: {task_id}"

    except Exception as e:
        error_msg = f"Task execution error: {type(e).__name__}: {e}"
        logger.log("ERROR", {
            "error_type": "TASK_EXECUTION_ERROR",
            "message": str(e),
        })
        return f"❌ {error_msg}"


# =============================================================================
# IN-CHAT RESUME
# =============================================================================

def handle_resume(
    user_input: str,
    conversation_store: ConversationStore,
    context_manager: ContextWindowManager,
    conversation: list,
    client,
    logger: SorenLogger,
) -> tuple:
    """
    Resume a previous conversation from within an active session.

    Usage:
        resume           — resumes the most recent saved conversation
        resume <id>      — resumes conversation with given session ID (prefix match OK)

    Returns:
        (updated_conversation, resumed_session_id) or (original_conversation, None) on failure
    """
    parts = user_input.strip().split(maxsplit=1)

    if len(parts) == 1:
        loaded = conversation_store.load_latest()
    else:
        session_id = parts[1].strip()
        loaded = conversation_store.load_by_id(session_id)

    if loaded is None:
        print("\n  No conversation found to resume.\n")
        return conversation, None

    loaded_session_id, messages, _metadata = loaded

    # Check token budget — if prior conversation is too large, summarize it
    token_estimate = context_manager.get_token_estimate(messages)
    max_context = context_manager.max_tokens

    # Reserve 40% of context for new conversation
    resume_budget = int(max_context * 0.6)

    if token_estimate > resume_budget:
        summary = summarize_for_resume(messages, client, context_manager)
        resumed_messages = inject_resume_summary(summary, conversation)
        print(
            f"\n  Resumed session {loaded_session_id} "
            f"(summarized from {len(messages)} messages to fit context window)\n"
        )
    else:
        resumed_messages = inject_resume_messages(messages, conversation)
        print(f"\n  Resumed session {loaded_session_id} ({len(messages)} messages loaded)\n")

    logger.log("RESUME", {
        "session_id": loaded_session_id,
        "messages_loaded": len(messages),
        "token_estimate": token_estimate,
        "summarized": token_estimate > resume_budget,
    })

    return resumed_messages, loaded_session_id


def summarize_for_resume(
    prior_messages: list,
    client,
    context_manager: ContextWindowManager,
) -> str:
    """
    Create a summary of a prior conversation for resume injection.
    Uses the existing context compression logic via Haiku.
    """
    from soren_context import summarize_conversation
    return summarize_conversation(prior_messages, client)


def inject_resume_summary(summary: str, current_conversation: list) -> list:
    """
    Inject a conversation summary as context when resuming.
    Preserves the original system prompt (conversation[0]) and adds
    the resume context right after it.
    """
    resume_message = {
        "role": "user",
        "content": (
            "[CONTEXT: Resuming a previous conversation. "
            "Here is a summary of what we discussed:]\n\n"
            f"{summary}\n\n"
            "[END CONTEXT. The conversation continues from here.]"
        ),
    }

    ack_message = {
        "role": "assistant",
        "content": (
            "I have the context from our previous conversation. "
            "I'm ready to continue where we left off. What would you like to work on?"
        ),
    }

    if current_conversation and current_conversation[0].get("role") == "system":
        return [current_conversation[0], resume_message, ack_message]
    else:
        return [resume_message, ack_message]


def inject_resume_messages(prior_messages: list, current_conversation: list) -> list:
    """
    Inject full prior messages into the conversation.
    Preserves current system prompt, replaces with prior message history.
    """
    system_prompt = None
    if current_conversation and current_conversation[0].get("role") == "system":
        system_prompt = current_conversation[0]

    # Check if prior messages start with a system prompt
    prior_system = None
    start_idx = 0
    if prior_messages and prior_messages[0].get("role") == "system":
        prior_system = prior_messages[0]
        start_idx = 1

    # Use current system prompt (it may have been updated since the old session)
    result = []
    if system_prompt:
        result.append(system_prompt)
    elif prior_system:
        result.append(prior_system)

    # Add all prior user/assistant exchanges
    result.extend(prior_messages[start_idx:])

    return result


# =============================================================================
# MAIN CHAT LOOP
# =============================================================================

def run_chat(config: SorenConfig):
    """Run the main interactive chat loop."""

    # Initialize all systems
    system_prompt = load_system_prompt(config.system_prompt_path)
    client = anthropic.Anthropic(api_key=config.api_key)
    security = SecurityValidator(config)
    trust = TrustSystem(config)
    logger = SorenLogger(config)
    tools = ToolExecutor(config, security, trust, logger)
    store = ConversationStore(config)
    engine6 = Engine6(config)
    halt_monitor = HaltMonitor()
    input_monitor = InputMonitor(halt_monitor)
    context_manager = ContextWindowManager()
    css_policy = CSSPolicyEngine(config)
    tribunal = CSSTribunal(config)
    policy_feedback = PolicyFeedbackLoop(config)

    # Session state
    session_id = generate_session_id()
    session_start = datetime.now()
    conversation: List[dict] = []
    total_input_tokens = 0
    total_output_tokens = 0
    total_tool_calls = 0
    total_user_inputs = 0
    resumed_from = None

    # Handle resumption
    if config.action == "resume":
        if config.resume_id:
            loaded = store.load_by_id(config.resume_id)
        else:
            loaded = store.load_latest()

        if loaded:
            old_session_id, old_conversation, old_metadata = loaded
            resumed_from = old_session_id

            # Prepare conversation for resumption (manage context window)
            conversation = store.prepare_resumption(old_conversation)

            print(f"📂 Resumed conversation {old_session_id}")
            print(f"   Messages loaded: {len(conversation)}")
            print(f"   Original messages: {len(old_conversation)}")
            if len(conversation) < len(old_conversation):
                print(f"   (Trimmed {len(old_conversation) - len(conversation)} old messages for context window)")
            print()
        else:
            target = config.resume_id or "latest"
            print(f"No conversation found to resume (searched for: {target})")
            print("Starting new conversation.\n")

    # Log session start
    logger.log("SESSION_START", {
        "session_id": session_id,
        "model": config.model,
        "resumed_from": resumed_from,
    })

    # Display startup info
    log_paths = logger.log_paths
    print(f"Session: {session_id}")
    for fmt, path in log_paths.items():
        print(f"Log ({fmt}): {path}")
    print(f"Model: {config.model}")
    print(trust.format_display())
    print("\nSoren is ready. Commands: quit | halt | resume [id] | audit [N|today|all] | task <goal>\n")

    while True:
        try:
            user_input = input("You: ")
        except (EOFError, KeyboardInterrupt):
            user_input = "quit"

        # Handle quit command
        if user_input.strip().lower() == "quit":
            _end_session(
                config, logger, store, session_id, session_start,
                conversation, total_input_tokens, total_output_tokens,
                total_tool_calls, total_user_inputs, resumed_from, trust,
            )
            break

        # Handle halt command (sets flag for autonomous execution)
        if user_input.strip().lower() == "halt":
            halt_monitor.request_halt("Governor issued halt command")
            print("\n🛑 Halt flag set. Will stop after current operation completes.")
            print("   (If no operation is running, this flag will be cleared on next input)\n")
            continue

        # Handle resume command (load previous conversation into session)
        if user_input.strip().lower().startswith("resume"):
            conversation, resumed_id = handle_resume(
                user_input, store, context_manager,
                conversation, client, logger,
            )
            if resumed_id:
                resumed_from = resumed_id
            continue

        # Handle audit command (in-chat session analysis)
        if user_input.strip().lower().startswith("audit"):
            audit_args = user_input.strip()[5:].strip()
            log_dir = os.path.join(
                os.path.dirname(os.path.abspath(__file__)), "logs"
            )
            report = handle_audit(audit_args, log_dir=log_dir)
            print(f"\n{report}\n")
            continue

        # Handle task command (autonomous multi-step execution)
        if user_input.strip().lower().startswith("task"):
            result = handle_task(
                user_input, client, config, tools,
                trust, halt_monitor, logger, css_policy, tribunal, policy_feedback
            )
            # Task result already printed by handler
            continue

        total_user_inputs += 1
        logger.log("USER_INPUT", {"text": user_input})
        conversation.append({"role": "user", "content": user_input})

        # Clear halt flag at start of new user message
        halt_monitor.clear()

        try:
            iteration = 0

            while iteration < config.max_tool_iterations:
                iteration += 1

                # Check for halt before starting new iteration
                if halt_monitor.should_halt():
                    reason = halt_monitor.get_halt_reason()
                    logger.log("HALT", {
                        "iteration": iteration,
                        "reason": reason,
                    })
                    print(f"\n🛑 HALTED: {reason}")
                    print(f"   Stopped at iteration {iteration}/{config.max_tool_iterations}")
                    print(f"   Ready for next command.\n")
                    input_monitor.stop_monitoring()
                    break

                # Check context window before API call
                conversation = context_manager.check_and_compress(
                    conversation, client, logger=logger,
                )

                # API call with retry
                def make_api_call():
                    return client.messages.create(
                        model=config.model,
                        max_tokens=config.max_tokens,
                        system=system_prompt,
                        tools=TOOL_SCHEMAS,
                        messages=conversation,
                    )

                with Timer() as api_timer:
                    message = retry_with_backoff(
                        make_api_call,
                        max_retries=config.retry_max_attempts,
                        initial_delay=config.retry_initial_delay,
                    )

                # Track tokens
                turn_in = message.usage.input_tokens
                turn_out = message.usage.output_tokens
                total_input_tokens += turn_in
                total_output_tokens += turn_out

                # Log API call
                logger.log("API_CALL", {
                    "iteration": iteration,
                    "max_iterations": config.max_tool_iterations,
                    "model": config.model,
                    "stop_reason": message.stop_reason,
                }, duration_ms=api_timer.duration_ms)

                logger.log("TOKEN_USAGE", {
                    "input_tokens": turn_in,
                    "output_tokens": turn_out,
                    "total_turn": turn_in + turn_out,
                    "session_total": total_input_tokens + total_output_tokens,
                })

                if message.stop_reason == "tool_use":
                    # BUG FIX: Append assistant's tool_use message to conversation
                    # BEFORE processing tools. Original code skipped this,
                    # causing context loss across iterations.
                    conversation.append({
                        "role": "assistant",
                        "content": message.content,
                    })

                    # Start monitoring for halt command during autonomous execution
                    input_monitor.start_monitoring()

                    # Execute all requested tools
                    tool_results = []
                    for block in message.content:
                        if block.type == "tool_use":
                            # Check halt before each tool execution
                            if halt_monitor.should_halt():
                                reason = halt_monitor.get_halt_reason()
                                logger.log("HALT", {
                                    "iteration": iteration,
                                    "reason": reason,
                                    "halted_before_tool": block.name,
                                })
                                print(f"\n🛑 HALTED: {reason}")
                                print(f"   Stopped before executing tool: {block.name}")
                                print(f"   Ready for next command.\n")
                                # Add error result for unexecuted tool
                                tool_results.append({
                                    "type": "tool_result",
                                    "tool_use_id": block.id,
                                    "content": "Execution halted by Governor",
                                    "is_error": True,
                                })
                                break  # Exit tool execution loop

                            total_tool_calls += 1

                            result, is_error = tools.execute(
                                tool_name=block.name,
                                tool_input=block.input,
                                iteration=iteration,
                                max_iterations=config.max_tool_iterations,
                            )

                            tool_results.append({
                                "type": "tool_result",
                                "tool_use_id": block.id,
                                "content": result,
                                **({"is_error": True} if is_error else {}),
                            })

                    # Send tool results back (if we have any)
                    if tool_results:
                        conversation.append({"role": "user", "content": tool_results})

                    # If halt was triggered, exit iteration loop
                    if halt_monitor.should_halt():
                        input_monitor.stop_monitoring()
                        break
                    # Loop continues — Claude processes results

                else:
                    # Final text response
                    reply_parts = []
                    for block in message.content:
                        if hasattr(block, "text"):
                            reply_parts.append(block.text)

                    reply = "\n".join(reply_parts) if reply_parts else "(no text response)"

                    logger.log("ASSISTANT_RESPONSE", {
                        "text": reply,
                        "iteration": iteration,
                    })

                    print(f"\nSoren: {reply}")
                    print(
                        f"  [tokens] turn: {turn_in}+{turn_out}={turn_in + turn_out}"
                        f" | session: {total_input_tokens}+{total_output_tokens}"
                        f"={total_input_tokens + total_output_tokens}"
                    )
                    print(f"  [iterations] {iteration}/{config.max_tool_iterations}")
                    print(trust.format_display())
                    print()

                    conversation.append({
                        "role": "assistant",
                        "content": message.content,
                    })

                    # Stop input monitoring - returning to main prompt
                    input_monitor.stop_monitoring()
                    break  # Exit tool loop

            # Max iterations warning
            if iteration >= config.max_tool_iterations and message.stop_reason == "tool_use":
                input_monitor.stop_monitoring()
                print(
                    f"\n⚠️  Reached max iterations ({config.max_tool_iterations}) "
                    f"without completion. Consider simplifying the task.\n"
                )

        except anthropic.AuthenticationError:
            input_monitor.stop_monitoring()
            print("\n❌ Fatal: Invalid API key. Check ANTHROPIC_API_KEY.")
            logger.log("ERROR", {"error_type": "AuthenticationError", "fatal": True})
            sys.exit(1)

        except anthropic.APIError as e:
            input_monitor.stop_monitoring()
            error_msg = f"API error: {e.message}"
            print(f"\n❌ {error_msg}")
            logger.log("ERROR", {"error_type": type(e).__name__, "message": str(e)})
            conversation.pop()  # Remove failed user message

        except (httpx.ConnectError, httpx.TimeoutException, anthropic.APIConnectionError) as e:
            input_monitor.stop_monitoring()
            error_msg = f"Connection failed after retries: {e}"
            print(f"\n❌ {error_msg}")
            logger.log("ERROR", {"error_type": type(e).__name__, "message": str(e)})
            conversation.pop()

        except Exception as e:
            input_monitor.stop_monitoring()
            error_msg = f"Unexpected error: {type(e).__name__}: {e}"
            print(f"\n❌ {error_msg}")
            logger.log("ERROR", {"error_type": type(e).__name__, "message": str(e)})
            conversation.pop()


def _end_session(
    config, logger, store, session_id, session_start,
    conversation, total_input_tokens, total_output_tokens,
    total_tool_calls, total_user_inputs, resumed_from, trust,
):
    """Clean up and save session on exit."""
    duration = datetime.now() - session_start
    duration_str = str(duration).split(".")[0]

    logger.log("SESSION_END", {
        "session_id": session_id,
        "duration": duration_str,
        "total_inputs": total_user_inputs,
        "total_tool_calls": total_tool_calls,
        "total_tokens": total_input_tokens + total_output_tokens,
    })

    # Save conversation
    filepath = store.save(
        session_id=session_id,
        conversation=conversation,
        metadata={
            "session_start": session_start.isoformat(),
            "duration": duration_str,
            "total_inputs": total_user_inputs,
            "total_tool_calls": total_tool_calls,
            "total_input_tokens": total_input_tokens,
            "total_output_tokens": total_output_tokens,
            "total_tokens": total_input_tokens + total_output_tokens,
            "resumed_from": resumed_from,
        },
    )

    print(f"\n📝 Conversation saved: {filepath}")
    print(f"   Session ID: {session_id}")
    print(f"   Duration: {duration_str}")
    print(f"   Tokens: {total_input_tokens + total_output_tokens:,}")
    print(trust.format_display())
    print("Goodbye!")


# =============================================================================
# ENTRY POINT
# =============================================================================

def main(argv=None):
    """Main entry point."""
    # Handle --audit before normal config parsing (no API key needed)
    raw_args = argv if argv is not None else sys.argv[1:]
    if "--audit" in raw_args:
        from soren_audit import AuditReader
        log_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs")
        reader = AuditReader(log_dir)
        summaries = reader.get_sessions()
        print(reader.format_summary(summaries))
        return

    config = build_config(argv)

    # Validate configuration
    errors = config.validate()
    if errors:
        for error in errors:
            print(f"❌ {error}")
        sys.exit(1)

    # Route to action
    if config.action == "list":
        handle_list(config)
    elif config.action == "search":
        handle_search(config)
    elif config.action in ("chat", "resume"):
        run_chat(config)
    else:
        print(f"Unknown action: {config.action}")
        sys.exit(1)


if __name__ == "__main__":
    main()
