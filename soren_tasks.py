"""
Soren Task Execution System

Enables autonomous multi-step task execution with plan-act-verify loop.
Governor provides goal → Soren generates plan → executes steps → verifies → reports.

Architecture:
- Task: Structured task with goal, plan, status, results
- TaskStep: Individual step with description, tool calls, verification criteria
- TaskPlanner: Generates execution plans via Claude
- TaskExecutor: Executes steps with verification gates, retry logic, trust integration
- TaskPersistence: Saves task state after each step
"""

import json
import logging
from dataclasses import dataclass, field, asdict
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import List, Optional, Dict, Any, Callable
from uuid import uuid4
import time
import anthropic

from soren_tools import ToolExecutor
from soren_trust import TrustSystem
from soren_css import (
    CSSPolicyEngine,
    ClaimType,
    UncertaintyBand,
    ActionBand,
)

# Use Python's standard logging module
import logging
logger = logging.getLogger(__name__)

# Configuration
MAX_PLAN_STEPS = 20  # Prevent resource exhaustion from huge plans
MAX_STEP_TIMEOUT = 300  # 5 minutes per step
TASK_DIR = Path("tasks")
TASKS_STATE_DIR = TASK_DIR / "state"


class TaskStatus(Enum):
    """Task lifecycle states"""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    HALTED = "halted"


class StepStatus(Enum):
    """Step lifecycle states"""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"


@dataclass
class TaskStep:
    """Individual step in task execution plan"""
    step_number: int
    description: str
    tool_calls: List[Dict[str, Any]]  # Expected tool calls: [{"tool": "write_file", "args": {...}}]
    verification: str  # How to verify this step succeeded
    claim_type: str = ClaimType.OPERATIONAL.value
    evidence: List[str] = field(default_factory=list)
    status: StepStatus = StepStatus.PENDING
    result: Optional[str] = None
    error: Optional[str] = None
    failure_class: Optional[str] = None
    retry_count: int = 0


@dataclass
class Task:
    """Structured task with execution plan and results"""
    task_id: str
    goal: str
    plan: List[TaskStep] = field(default_factory=list)
    status: TaskStatus = TaskStatus.PENDING
    results: List[str] = field(default_factory=list)
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    completed_at: Optional[str] = None
    error: Optional[str] = None
    governor_override_count: int = 0
    uncertainty_band: str = "medium"

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization"""
        return {
            "task_id": self.task_id,
            "goal": self.goal,
            "plan": [
                {
                    "step_number": step.step_number,
                    "description": step.description,
                    "tool_calls": step.tool_calls,
                    "verification": step.verification,
                    "claim_type": step.claim_type,
                    "evidence": step.evidence,
                    "status": step.status.value,
                    "result": step.result,
                    "error": step.error,
                    "failure_class": step.failure_class,
                    "retry_count": step.retry_count
                }
                for step in self.plan
            ],
            "status": self.status.value,
            "results": self.results,
            "created_at": self.created_at,
            "completed_at": self.completed_at,
            "error": self.error,
            "governor_override_count": self.governor_override_count,
            "uncertainty_band": self.uncertainty_band,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Task":
        """Create Task from dictionary"""
        task = cls(
            task_id=data["task_id"],
            goal=data["goal"],
            status=TaskStatus(data["status"]),
            results=data.get("results", []),
            created_at=data.get("created_at", datetime.now().isoformat()),
            completed_at=data.get("completed_at"),
            error=data.get("error"),
            governor_override_count=data.get("governor_override_count", 0),
            uncertainty_band=data.get("uncertainty_band", "medium"),
        )

        # Reconstruct plan
        for step_data in data.get("plan", []):
            step = TaskStep(
                step_number=step_data["step_number"],
                description=step_data["description"],
                tool_calls=step_data["tool_calls"],
                verification=step_data["verification"],
                claim_type=step_data.get("claim_type", ClaimType.OPERATIONAL.value),
                evidence=step_data.get("evidence", []),
                status=StepStatus(step_data["status"]),
                result=step_data.get("result"),
                error=step_data.get("error"),
                failure_class=step_data.get("failure_class"),
                retry_count=step_data.get("retry_count", 0)
            )
            task.plan.append(step)

        return task


class TaskPlanner:
    """Generates execution plans via Claude"""

    def __init__(self, client: anthropic.Anthropic, model: str, tools_registry: Any):
        self.client = client
        self.model = model
        self.tools_registry = self._normalize_tools_registry(tools_registry)

    @staticmethod
    def _normalize_tools_registry(tools_registry: Any) -> Dict[str, Dict[str, Any]]:
        """Normalize tool definitions to {tool_name: tool_definition}."""
        if isinstance(tools_registry, dict):
            return tools_registry

        if isinstance(tools_registry, list):
            normalized = {}
            for tool in tools_registry:
                if isinstance(tool, dict) and "name" in tool:
                    normalized[tool["name"]] = {
                        "description": tool.get("description", ""),
                        "parameters": tool.get("input_schema", {}),
                    }
            return normalized

        return {}

    def generate_plan(self, goal: str) -> List[TaskStep]:
        """
        Generate execution plan for goal using Claude.

        Returns list of TaskStep objects.
        Raises ValueError if plan is invalid or exceeds MAX_PLAN_STEPS.
        """
        logger.info(f"Generating execution plan for goal: {goal}")

        # Build tool descriptions for prompt
        tool_descriptions = []
        for tool_name, tool_def in self.tools_registry.items():
            desc = f"- {tool_name}: {tool_def.get('description', 'No description')}"
            if 'parameters' in tool_def:
                params = tool_def['parameters'].get('properties', {})
                param_list = ", ".join(params.keys())
                desc += f" (params: {param_list})"
            tool_descriptions.append(desc)

        tools_text = "\n".join(tool_descriptions)

        # Planning prompt with explicit JSON schema and examples
        planning_prompt = f"""You are planning the execution of a task. Generate a structured execution plan.

GOAL: {goal}

AVAILABLE TOOLS:
{tools_text}

INSTRUCTIONS:
1. Break the goal into discrete steps (maximum {MAX_PLAN_STEPS} steps)
2. For each step, specify:
   - description: What this step does
   - tool_calls: List of tool calls needed (with exact tool names and expected arguments)
   - verification: How to verify this step succeeded
   - claim_type: one of ["operational", "analytical", "security", "creative"]
   - evidence: list of expected evidence artifacts (strings) proving completion

3. Return ONLY a JSON object with this exact structure:
{{
  "steps": [
    {{
      "description": "Create hello.txt file with content",
	      "tool_calls": [
        {{
          "tool": "write_file",
          "args": {{"path": "hello.txt", "content": "Hello from Soren"}}
        }}
      ],
	      "verification": "File hello.txt exists and contains the expected content"
	      "claim_type": "operational",
	      "evidence": ["write_file success message"]
	    }},
    {{
      "description": "Verify file was created successfully",
	      "tool_calls": [
        {{
          "tool": "read_file",
          "args": {{"path": "hello.txt"}}
        }}
      ],
	      "verification": "read_file returns content matching 'Hello from Soren'"
	      "claim_type": "operational",
	      "evidence": ["read_file output contains Hello from Soren"]
	    }}
  ]
}}

IMPORTANT:
- Return ONLY the JSON object, no explanatory text before or after
- Use exact tool names from the available tools list
- Keep the plan minimal and focused on the goal
- Each step should be verifiable
"""

        try:
            response = self._call_claude_with_retry(planning_prompt, max_tokens=2000)

            plan_text = response.content[0].text.strip()
            logger.debug(f"Raw plan response: {plan_text}")

            # Parse JSON (handle markdown code blocks if present)
            if "```json" in plan_text:
                plan_text = plan_text.split("```json")[1].split("```")[0].strip()
            elif "```" in plan_text:
                plan_text = plan_text.split("```")[1].split("```")[0].strip()

            plan_data = json.loads(plan_text)

            # Validate plan structure
            if "steps" not in plan_data:
                raise ValueError("Plan missing 'steps' key")

            steps = plan_data["steps"]

            if len(steps) == 0:
                raise ValueError("Plan has no steps")

            if len(steps) > MAX_PLAN_STEPS:
                raise ValueError(f"Plan has {len(steps)} steps, exceeds limit of {MAX_PLAN_STEPS}")

            # Convert to TaskStep objects
            task_steps = []
            for i, step_data in enumerate(steps, 1):
                step = TaskStep(
                    step_number=i,
                    description=step_data.get("description", f"Step {i}"),
                    tool_calls=step_data.get("tool_calls", []),
                    verification=step_data.get("verification", "Step completed without errors"),
                    claim_type=step_data.get("claim_type", ClaimType.OPERATIONAL.value),
                    evidence=step_data.get("evidence", []),
                )
                task_steps.append(step)

            logger.info(f"Generated plan with {len(task_steps)} steps")
            return task_steps

        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse plan JSON: {e}")
            raise ValueError(f"Claude returned invalid JSON plan: {e}")
        except anthropic.APIError as e:
            logger.error(f"API error during planning: {e}")
            raise ValueError(f"Failed to generate plan due to API error: {e}")

    def _call_claude_with_retry(
        self,
        prompt: str,
        max_tokens: int,
        max_retries: int = 2,
        initial_delay: float = 1.0,
    ):
        """Call Claude with bounded retries for transient API failures."""
        delay = initial_delay
        for attempt in range(max_retries + 1):
            try:
                return self.client.messages.create(
                    model=self.model,
                    max_tokens=max_tokens,
                    messages=[{"role": "user", "content": prompt}],
                )
            except anthropic.APIError:
                if attempt >= max_retries:
                    raise
                time.sleep(delay)
                delay *= 2


class TaskExecutor:
    """Executes task plans with verification gates and retry logic"""

    def __init__(
        self,
        client: anthropic.Anthropic,
        model: str,
        tool_executor: ToolExecutor,
        trust_system: TrustSystem,
        confirm_callback: Callable,
        halt_check: Callable,
        css_policy: Optional[CSSPolicyEngine] = None,
    ):
        self.client = client
        self.model = model
        self.tool_executor = tool_executor
        self.trust_system = trust_system
        self.confirm_callback = confirm_callback
        self.halt_check = halt_check
        self.css_policy = css_policy

    def execute_task(self, task: Task) -> Task:
        """
        Execute task plan step-by-step with verification gates.

        Returns updated Task object.
        Saves state after each step.
        """
        logger.info(f"Starting task execution: {task.task_id}")
        task.status = TaskStatus.RUNNING
        self._save_task_state(task)

        try:
            for step in task.plan:
                # Check for halt between steps
                if self.halt_check():
                    logger.warning("Halt detected, stopping task execution")
                    task.status = TaskStatus.HALTED
                    task.error = "Task halted by Governor"
                    self._save_task_state(task)
                    return task

                # Execute step (with retry logic)
                self._execute_step(task, step)

                # Save state after each step
                self._save_task_state(task)

                # If step failed after retry, fail the task
                if step.status == StepStatus.FAILED:
                    task.status = TaskStatus.FAILED
                    task.error = f"Step {step.step_number} failed: {step.error}"
                    logger.error(f"Task failed at step {step.step_number}: {step.error}")
                    return task

            # All steps completed
            task.status = TaskStatus.COMPLETED
            task.completed_at = datetime.now().isoformat()
            logger.info(f"Task completed successfully: {task.task_id}")

        except Exception as e:
            logger.error(f"Unexpected error during task execution: {e}", exc_info=True)
            task.status = TaskStatus.FAILED
            task.error = f"Unexpected error: {str(e)}"

        self._save_task_state(task)
        return task

    def _execute_step(self, task: Task, step: TaskStep):
        """Execute a single step with retry logic"""
        max_retries = 1

        while step.retry_count <= max_retries:
            try:
                logger.info(f"Executing step {step.step_number}: {step.description}")
                step.status = StepStatus.RUNNING
                attempt_started = time.monotonic()
                deadline = attempt_started + MAX_STEP_TIMEOUT

                # Execute tool calls for this step
                step_results = []
                for tool_call in step.tool_calls:
                    tool_name = tool_call.get("tool")
                    tool_args = dict(tool_call.get("args", {}))

                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise TimeoutError(
                            f"Step {step.step_number} exceeded timeout of {MAX_STEP_TIMEOUT} seconds"
                        )

                    # Enforce timeout budget for shell commands so subprocess execution is bounded.
                    if tool_name == "shell_command":
                        requested_timeout = tool_args.get("timeout")
                        if requested_timeout is None:
                            tool_args["timeout"] = max(1, int(remaining))
                        else:
                            tool_args["timeout"] = max(
                                1,
                                min(int(requested_timeout), int(remaining)),
                            )

                    if self.css_policy:
                        operation_decision = self.css_policy.evaluate_tool_operation(
                            tool_name, uncertainty_band=UncertaintyBand.MEDIUM
                        )
                        if operation_decision.action_band == ActionBand.HALT:
                            raise RuntimeError(
                                f"CSS policy halt for {tool_name}: {operation_decision.reason}"
                            )

                    logger.debug(f"Tool call: {tool_name} with args {tool_args}")

                    # Trust system check - pass confirm_callback through
                    execution = self.tool_executor.execute(
                        tool_name,
                        tool_args,
                        iteration=step.step_number,
                        max_iterations=max(len(task.plan), 1),
                        confirm_callback=self.confirm_callback
                    )

                    if isinstance(execution, tuple) and len(execution) == 2:
                        result, is_error = execution
                    else:
                        result, is_error = execution, False

                    if is_error:
                        if isinstance(result, str) and result.startswith("Cancelled:"):
                            task.governor_override_count += 1
                        raise RuntimeError(str(result))

                    step_results.append(f"{tool_name}: {result}")

                    if time.monotonic() > deadline:
                        raise TimeoutError(
                            f"Step {step.step_number} exceeded timeout of {MAX_STEP_TIMEOUT} seconds"
                        )

                step.result = "; ".join(step_results)

                if self.css_policy:
                    claim_type = self._parse_claim_type(step.claim_type)
                    ok, missing = self.css_policy.validate_evidence(claim_type, step_results)
                    if not ok:
                        step.error = "Evidence contract unmet: " + "; ".join(missing)
                        if step.retry_count < max_retries:
                            step.retry_count += 1
                            logger.warning(
                                f"Step {step.step_number} evidence contract unmet, retrying "
                                f"(attempt {step.retry_count + 1})"
                            )
                            continue
                        step.status = StepStatus.FAILED
                        step.failure_class = self.css_policy.classify_failure(
                            step.error
                        ).value
                        return

                # Verify step succeeded
                verification_passed = self._verify_step(step, task.goal)

                if verification_passed:
                    step.status = StepStatus.COMPLETED
                    task.results.append(f"Step {step.step_number}: {step.result}")
                    logger.info(f"Step {step.step_number} completed successfully")
                    return
                else:
                    # Verification failed
                    if step.retry_count < max_retries:
                        step.retry_count += 1
                        logger.warning(f"Step {step.step_number} verification failed, retrying (attempt {step.retry_count + 1})")
                        continue
                    else:
                        step.status = StepStatus.FAILED
                        step.error = "Verification failed after retry"
                        if self.css_policy:
                            step.failure_class = self.css_policy.classify_failure(
                                step.error
                            ).value
                        logger.error(f"Step {step.step_number} failed verification after {max_retries} retries")
                        return

            except Exception as e:
                logger.error(f"Error executing step {step.step_number}: {e}", exc_info=True)

                if step.retry_count < max_retries:
                    step.retry_count += 1
                    step.error = str(e)
                    logger.warning(f"Step {step.step_number} failed, retrying (attempt {step.retry_count + 1})")
                    continue
                else:
                    step.status = StepStatus.FAILED
                    step.error = f"Failed after {max_retries} retries: {str(e)}"
                    if self.css_policy:
                        step.failure_class = self.css_policy.classify_failure(
                            step.error
                        ).value
                    return

    def _verify_step(self, step: TaskStep, goal: str) -> bool:
        """
        Verify step succeeded using Claude.

        Returns True if verification passed, False otherwise.
        Conservative: unclear responses treated as failure.
        """
        verification_prompt = f"""You are verifying a step in task execution.

GOAL: {goal}

STEP: {step.description}

VERIFICATION CRITERIA: {step.verification}

STEP RESULT: {step.result}

QUESTION: Did this step succeed according to the verification criteria?

Respond with ONLY one word:
- "PASS" if verification criteria are clearly met
- "FAIL" if verification criteria are not met or result indicates error

Be strict: if uncertain or result is ambiguous, respond "FAIL".
"""

        try:
            response = self.client.messages.create(
                model=self.model,
                max_tokens=50,
                messages=[{"role": "user", "content": verification_prompt}]
            )

            verdict = response.content[0].text.strip().upper()
            logger.debug(f"Verification verdict for step {step.step_number}: {verdict}")

            # Conservative: only exact PASS counts as success
            if verdict == "PASS":
                return True

            if self.css_policy:
                if verdict == "FAIL":
                    step.failure_class = "verification_failure"
                else:
                    step.failure_class = "verification_ambiguity"
            return False

        except Exception as e:
            logger.error(f"Verification failed with error: {e}")
            # Conservative: errors during verification = failed verification
            if self.css_policy:
                step.failure_class = "external_api_error"
            return False

    @staticmethod
    def _parse_claim_type(value: str) -> ClaimType:
        try:
            return ClaimType(value)
        except ValueError:
            return ClaimType.OPERATIONAL

    def _save_task_state(self, task: Task):
        """Save task state to JSON file"""
        try:
            TASKS_STATE_DIR.mkdir(parents=True, exist_ok=True)
            state_file = TASKS_STATE_DIR / f"{task.task_id}.json"

            with open(state_file, 'w') as f:
                json.dump(task.to_dict(), f, indent=2)

            logger.debug(f"Saved task state to {state_file}")

        except Exception as e:
            logger.error(f"Failed to save task state: {e}", exc_info=True)


def load_task_from_file(task_file_path: str) -> str:
    """
    Load task goal from file.

    Security: Only allows files within tasks/ directory.
    Raises ValueError if path is invalid or file doesn't exist.
    """
    # Resolve path and check it's within tasks/ directory
    try:
        file_path = Path(task_file_path).expanduser().resolve()
        tasks_dir = TASK_DIR.resolve()

        # Security check: must be within tasks/ directory
        try:
            file_path.relative_to(tasks_dir)
        except ValueError:
            raise ValueError(f"Task file must be within {tasks_dir} directory")

        if not file_path.exists():
            raise ValueError(f"Task file not found: {task_file_path}")

        # Read goal from file (expect first non-empty line or full content)
        with open(file_path, 'r') as f:
            content = f.read().strip()

        if not content:
            raise ValueError(f"Task file is empty: {task_file_path}")

        logger.info(f"Loaded task from file: {task_file_path}")
        return content

    except Exception as e:
        logger.error(f"Failed to load task from file: {e}")
        raise ValueError(f"Could not load task file: {e}")


def generate_task_id() -> str:
    """Generate unique task ID"""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    return f"task_{timestamp}_{uuid4().hex[:6]}"
