"""
Tests for autonomous task execution system.

Covers:
- Task model and serialization
- Plan generation
- Step execution with verification
- Retry logic
- Halt integration
- Trust system integration
- Task persistence
- File loading with path validation
"""

import json
import pytest
import tempfile
from pathlib import Path
from unittest.mock import Mock, MagicMock, patch, call
from datetime import datetime

from soren_tasks import (
    Task, TaskStep, TaskStatus, StepStatus,
    TaskPlanner, TaskExecutor,
    load_task_from_file, generate_task_id,
    MAX_PLAN_STEPS, TASK_DIR
)
from soren_tools import ToolExecutor
from soren_trust import TrustSystem


# =============================================================================
# TASK MODEL TESTS
# =============================================================================

def test_task_creation():
    """Test Task object creation with defaults"""
    task = Task(task_id="test_001", goal="Test goal")
    assert task.task_id == "test_001"
    assert task.goal == "Test goal"
    assert task.status == TaskStatus.PENDING
    assert len(task.plan) == 0
    assert len(task.results) == 0
    assert task.error is None


def test_task_serialization():
    """Test Task to_dict and from_dict round-trip"""
    step = TaskStep(
        step_number=1,
        description="Test step",
        tool_calls=[{"tool": "read_file", "args": {"path": "test.txt"}}],
        verification="File contains expected content",
        status=StepStatus.COMPLETED,
        result="Success"
    )

    task = Task(task_id="test_002", goal="Test serialization")
    task.plan.append(step)
    task.status = TaskStatus.COMPLETED
    task.results.append("Step 1: Success")
    task.completed_at = datetime.now().isoformat()

    # Serialize
    data = task.to_dict()
    assert data["task_id"] == "test_002"
    assert data["goal"] == "Test serialization"
    assert data["status"] == "completed"
    assert len(data["plan"]) == 1
    assert data["plan"][0]["step_number"] == 1
    assert data["plan"][0]["status"] == "completed"

    # Deserialize
    restored = Task.from_dict(data)
    assert restored.task_id == task.task_id
    assert restored.goal == task.goal
    assert restored.status == task.status
    assert len(restored.plan) == len(task.plan)
    assert restored.plan[0].step_number == step.step_number
    assert restored.plan[0].description == step.description
    assert restored.plan[0].status == step.status


def test_generate_task_id():
    """Test task ID generation"""
    task_id = generate_task_id()
    assert task_id.startswith("task_")
    assert len(task_id) > 10  # Has timestamp

    # IDs should be unique (different timestamps)
    task_id2 = generate_task_id()
    # May be equal if generated in same second, but structure should be correct
    assert task_id2.startswith("task_")


# =============================================================================
# TASK PLANNING TESTS
# =============================================================================

def test_plan_generation_success():
    """Test successful plan generation from Claude"""
    mock_client = Mock()
    mock_response = Mock()
    mock_response.content = [Mock(text=json.dumps({
        "steps": [
            {
                "description": "Create file",
                "tool_calls": [{"tool": "write_file", "args": {"path": "test.txt", "content": "Hello"}}],
                "verification": "File exists"
            },
            {
                "description": "Verify file",
                "tool_calls": [{"tool": "read_file", "args": {"path": "test.txt"}}],
                "verification": "Content matches"
            }
        ]
    }))]
    mock_client.messages.create.return_value = mock_response

    planner = TaskPlanner(mock_client, "claude-3-5-sonnet-20241022", {"write_file": {}, "read_file": {}})
    steps = planner.generate_plan("Create and verify a file")

    assert len(steps) == 2
    assert steps[0].step_number == 1
    assert steps[0].description == "Create file"
    assert steps[0].tool_calls[0]["tool"] == "write_file"
    assert steps[1].step_number == 2


def test_plan_generation_with_markdown_code_block():
    """Test plan parsing when Claude returns JSON in markdown code block"""
    mock_client = Mock()
    plan_json = {
        "steps": [
            {
                "description": "Test step",
                "tool_calls": [{"tool": "test_tool", "args": {}}],
                "verification": "Success"
            }
        ]
    }
    mock_response = Mock()
    mock_response.content = [Mock(text=f"```json\n{json.dumps(plan_json)}\n```")]
    mock_client.messages.create.return_value = mock_response

    planner = TaskPlanner(mock_client, "claude-3-5-sonnet-20241022", {})
    steps = planner.generate_plan("Test goal")

    assert len(steps) == 1
    assert steps[0].description == "Test step"


def test_plan_generation_accepts_tool_schema_list():
    """TaskPlanner should accept Anthropic-style tool schema list input."""
    mock_client = Mock()
    mock_response = Mock()
    mock_response.content = [Mock(text=json.dumps({
        "steps": [
            {
                "description": "Create file",
                "tool_calls": [{"tool": "write_file", "args": {"filepath": "a.txt", "content": "x"}}],
                "verification": "File exists"
            }
        ]
    }))]
    mock_client.messages.create.return_value = mock_response

    tool_schema_list = [
        {
            "name": "write_file",
            "description": "Write a file",
            "input_schema": {
                "type": "object",
                "properties": {
                    "filepath": {"type": "string"},
                    "content": {"type": "string"},
                },
            },
        }
    ]

    planner = TaskPlanner(mock_client, "claude-3-5-sonnet-20241022", tool_schema_list)
    steps = planner.generate_plan("Create file")
    assert len(steps) == 1
    assert steps[0].tool_calls[0]["tool"] == "write_file"


def test_plan_generation_exceeds_max_steps():
    """Test plan rejection when it exceeds MAX_PLAN_STEPS"""
    mock_client = Mock()
    # Generate plan with too many steps
    steps_data = [
        {
            "description": f"Step {i}",
            "tool_calls": [{"tool": "test_tool", "args": {}}],
            "verification": "Success"
        }
        for i in range(MAX_PLAN_STEPS + 5)
    ]
    mock_response = Mock()
    mock_response.content = [Mock(text=json.dumps({"steps": steps_data}))]
    mock_client.messages.create.return_value = mock_response

    planner = TaskPlanner(mock_client, "claude-3-5-sonnet-20241022", {})

    with pytest.raises(ValueError, match="exceeds limit"):
        planner.generate_plan("Too many steps")


def test_plan_generation_invalid_json():
    """Test plan generation with invalid JSON response"""
    mock_client = Mock()
    mock_response = Mock()
    mock_response.content = [Mock(text="This is not valid JSON {{{")]
    mock_client.messages.create.return_value = mock_response

    planner = TaskPlanner(mock_client, "claude-3-5-sonnet-20241022", {})

    with pytest.raises(ValueError, match="invalid JSON"):
        planner.generate_plan("Test goal")


def test_plan_generation_missing_steps_key():
    """Test plan generation when response missing 'steps' key"""
    mock_client = Mock()
    mock_response = Mock()
    mock_response.content = [Mock(text=json.dumps({"wrong_key": []}))]
    mock_client.messages.create.return_value = mock_response

    planner = TaskPlanner(mock_client, "claude-3-5-sonnet-20241022", {})

    with pytest.raises(ValueError, match="missing 'steps'"):
        planner.generate_plan("Test goal")


def test_plan_generation_empty_plan():
    """Test plan generation with empty steps list"""
    mock_client = Mock()
    mock_response = Mock()
    mock_response.content = [Mock(text=json.dumps({"steps": []}))]
    mock_client.messages.create.return_value = mock_response

    planner = TaskPlanner(mock_client, "claude-3-5-sonnet-20241022", {})

    with pytest.raises(ValueError, match="no steps"):
        planner.generate_plan("Test goal")


# =============================================================================
# TASK EXECUTION TESTS
# =============================================================================

def test_task_execution_success():
    """Test successful task execution through all steps"""
    # Mock dependencies
    mock_client = Mock()
    mock_tool_executor = Mock()
    mock_trust = Mock()
    mock_confirm = Mock()
    mock_halt_check = Mock(return_value=False)

    # Mock verification responses (PASS for all steps)
    mock_client.messages.create.side_effect = [
        Mock(content=[Mock(text="PASS")]),  # Step 1 verification
        Mock(content=[Mock(text="PASS")]),  # Step 2 verification
    ]

    # Mock tool execution results
    mock_tool_executor.execute.side_effect = ["File created", "File content: Hello"]

    # Create task with plan
    task = Task(task_id="test_003", goal="Test execution")
    task.plan = [
        TaskStep(
            step_number=1,
            description="Create file",
            tool_calls=[{"tool": "write_file", "args": {"path": "test.txt"}}],
            verification="File exists"
        ),
        TaskStep(
            step_number=2,
            description="Read file",
            tool_calls=[{"tool": "read_file", "args": {"path": "test.txt"}}],
            verification="Content correct"
        ),
    ]

    # Execute
    executor = TaskExecutor(
        mock_client, "claude-3-5-sonnet-20241022",
        mock_tool_executor, mock_trust, mock_confirm, mock_halt_check
    )

    with patch.object(executor, '_save_task_state'):
        result_task = executor.execute_task(task)

    assert result_task.status == TaskStatus.COMPLETED
    assert len(result_task.results) == 2
    assert all(step.status == StepStatus.COMPLETED for step in result_task.plan)


def test_task_execution_step_failure_with_retry():
    """Test step failure triggers retry, then succeeds"""
    mock_client = Mock()
    mock_tool_executor = Mock()
    mock_trust = Mock()
    mock_confirm = Mock()
    mock_halt_check = Mock(return_value=False)

    # First verification fails, second passes (after retry)
    mock_client.messages.create.side_effect = [
        Mock(content=[Mock(text="FAIL")]),  # First attempt
        Mock(content=[Mock(text="PASS")]),  # Retry succeeds
    ]

    mock_tool_executor.execute.return_value = "Success"

    task = Task(task_id="test_004", goal="Test retry")
    task.plan = [
        TaskStep(
            step_number=1,
            description="Test step",
            tool_calls=[{"tool": "test_tool", "args": {}}],
            verification="Success"
        ),
    ]

    executor = TaskExecutor(
        mock_client, "claude-3-5-sonnet-20241022",
        mock_tool_executor, mock_trust, mock_confirm, mock_halt_check
    )

    with patch.object(executor, '_save_task_state'):
        result_task = executor.execute_task(task)

    assert result_task.status == TaskStatus.COMPLETED
    assert result_task.plan[0].retry_count == 1


def test_task_execution_step_fails_after_retry():
    """Test step failure after retry causes task failure"""
    mock_client = Mock()
    mock_tool_executor = Mock()
    mock_trust = Mock()
    mock_confirm = Mock()
    mock_halt_check = Mock(return_value=False)

    # Both attempts fail verification
    mock_client.messages.create.side_effect = [
        Mock(content=[Mock(text="FAIL")]),
        Mock(content=[Mock(text="FAIL")]),
    ]

    mock_tool_executor.execute.return_value = "Tool result"

    task = Task(task_id="test_005", goal="Test failure")
    task.plan = [
        TaskStep(
            step_number=1,
            description="Failing step",
            tool_calls=[{"tool": "test_tool", "args": {}}],
            verification="Must succeed"
        ),
    ]

    executor = TaskExecutor(
        mock_client, "claude-3-5-sonnet-20241022",
        mock_tool_executor, mock_trust, mock_confirm, mock_halt_check
    )

    with patch.object(executor, '_save_task_state'):
        result_task = executor.execute_task(task)

    assert result_task.status == TaskStatus.FAILED
    assert result_task.plan[0].status == StepStatus.FAILED
    assert result_task.plan[0].retry_count == 1
    assert "Verification failed" in result_task.error


def test_task_execution_tool_exception_with_retry():
    """Test tool execution exception triggers retry"""
    mock_client = Mock()
    mock_tool_executor = Mock()
    mock_trust = Mock()
    mock_confirm = Mock()
    mock_halt_check = Mock(return_value=False)

    # First call raises exception, second succeeds
    mock_tool_executor.execute.side_effect = [
        Exception("Tool error"),
        "Success"
    ]

    # Verification passes after successful retry
    mock_client.messages.create.return_value = Mock(content=[Mock(text="PASS")])

    task = Task(task_id="test_006", goal="Test exception retry")
    task.plan = [
        TaskStep(
            step_number=1,
            description="Test step",
            tool_calls=[{"tool": "test_tool", "args": {}}],
            verification="Success"
        ),
    ]

    executor = TaskExecutor(
        mock_client, "claude-3-5-sonnet-20241022",
        mock_tool_executor, mock_trust, mock_confirm, mock_halt_check
    )

    with patch.object(executor, '_save_task_state'):
        result_task = executor.execute_task(task)

    assert result_task.status == TaskStatus.COMPLETED
    assert result_task.plan[0].retry_count == 1


# =============================================================================
# HALT INTEGRATION TESTS
# =============================================================================

def test_task_execution_halt_between_steps():
    """Test halt command stops execution between steps"""
    mock_client = Mock()
    mock_tool_executor = Mock()
    mock_trust = Mock()
    mock_confirm = Mock()

    # Halt after first step - need enough False values for first step execution
    # then True to trigger halt before second step
    halt_calls = [False, True]  # Check before step 1 (no halt), check before step 2 (halt)
    mock_halt_check = Mock(side_effect=halt_calls)

    # First step verification passes
    mock_client.messages.create.return_value = Mock(content=[Mock(text="PASS")])
    mock_tool_executor.execute.return_value = "Success"

    task = Task(task_id="test_007", goal="Test halt")
    task.plan = [
        TaskStep(1, "Step 1", [{"tool": "test_tool", "args": {}}], "Success"),
        TaskStep(2, "Step 2", [{"tool": "test_tool", "args": {}}], "Success"),
    ]

    executor = TaskExecutor(
        mock_client, "claude-3-5-sonnet-20241022",
        mock_tool_executor, mock_trust, mock_confirm, mock_halt_check
    )

    with patch.object(executor, '_save_task_state'):
        result_task = executor.execute_task(task)

    assert result_task.status == TaskStatus.HALTED
    assert result_task.plan[0].status == StepStatus.COMPLETED
    assert result_task.plan[1].status == StepStatus.PENDING  # Never executed
    assert "halted" in result_task.error.lower()


def test_task_execution_halt_at_start():
    """Test halt before any steps execute"""
    mock_client = Mock()
    mock_tool_executor = Mock()
    mock_trust = Mock()
    mock_confirm = Mock()
    mock_halt_check = Mock(return_value=True)  # Halt immediately

    task = Task(task_id="test_008", goal="Test immediate halt")
    task.plan = [
        TaskStep(1, "Step 1", [{"tool": "test_tool", "args": {}}], "Success"),
    ]

    executor = TaskExecutor(
        mock_client, "claude-3-5-sonnet-20241022",
        mock_tool_executor, mock_trust, mock_confirm, mock_halt_check
    )

    with patch.object(executor, '_save_task_state'):
        result_task = executor.execute_task(task)

    assert result_task.status == TaskStatus.HALTED
    assert result_task.plan[0].status == StepStatus.PENDING


# =============================================================================
# VERIFICATION TESTS
# =============================================================================

def test_verification_conservative_on_unclear():
    """Test verification treats unclear responses as failure"""
    mock_client = Mock()
    mock_tool_executor = Mock()
    mock_trust = Mock()
    mock_confirm = Mock()
    mock_halt_check = Mock(return_value=False)

    # Unclear/ambiguous verification responses
    mock_client.messages.create.side_effect = [
        Mock(content=[Mock(text="Maybe")]),  # Ambiguous
        Mock(content=[Mock(text="I'm not sure")]),  # Retry still unclear
    ]

    mock_tool_executor.execute.return_value = "Tool result"

    task = Task(task_id="test_009", goal="Test unclear verification")
    task.plan = [
        TaskStep(1, "Test step", [{"tool": "test_tool", "args": {}}], "Success"),
    ]

    executor = TaskExecutor(
        mock_client, "claude-3-5-sonnet-20241022",
        mock_tool_executor, mock_trust, mock_confirm, mock_halt_check
    )

    with patch.object(executor, '_save_task_state'):
        result_task = executor.execute_task(task)

    # Should fail because verification was unclear
    assert result_task.status == TaskStatus.FAILED


def test_verification_api_error_treated_as_failure():
    """Test verification API error is treated as failed verification"""
    mock_client = Mock()
    mock_tool_executor = Mock()
    mock_trust = Mock()
    mock_confirm = Mock()
    mock_halt_check = Mock(return_value=False)

    # Verification API call fails
    mock_client.messages.create.side_effect = Exception("API error")

    mock_tool_executor.execute.return_value = "Tool result"

    task = Task(task_id="test_010", goal="Test verification error")
    task.plan = [
        TaskStep(1, "Test step", [{"tool": "test_tool", "args": {}}], "Success"),
    ]

    executor = TaskExecutor(
        mock_client, "claude-3-5-sonnet-20241022",
        mock_tool_executor, mock_trust, mock_confirm, mock_halt_check
    )

    with patch.object(executor, '_save_task_state'):
        result_task = executor.execute_task(task)

    # Should fail due to verification error
    assert result_task.status == TaskStatus.FAILED


def test_verification_requires_exact_pass():
    """Verification should reject verdicts like 'NOT PASS'."""
    mock_client = Mock()
    mock_tool_executor = Mock()
    mock_trust = Mock()
    mock_confirm = Mock()
    mock_halt_check = Mock(return_value=False)

    mock_client.messages.create.side_effect = [
        Mock(content=[Mock(text="NOT PASS")]),
        Mock(content=[Mock(text="FAIL")]),
    ]
    mock_tool_executor.execute.return_value = "Tool result"

    task = Task(task_id="test_010b", goal="Test exact pass")
    task.plan = [
        TaskStep(1, "Test step", [{"tool": "test_tool", "args": {}}], "Success"),
    ]

    executor = TaskExecutor(
        mock_client, "claude-3-5-sonnet-20241022",
        mock_tool_executor, mock_trust, mock_confirm, mock_halt_check
    )

    with patch.object(executor, '_save_task_state'):
        result_task = executor.execute_task(task)

    assert result_task.status == TaskStatus.FAILED


# =============================================================================
# TRUST INTEGRATION TEST
# =============================================================================

def test_task_execution_respects_trust_system():
    """Test tool execution goes through trust system"""
    mock_client = Mock()
    mock_tool_executor = Mock()
    mock_trust = Mock()
    confirm_callback = Mock()
    mock_halt_check = Mock(return_value=False)

    mock_client.messages.create.return_value = Mock(content=[Mock(text="PASS")])
    mock_tool_executor.execute.return_value = "Success"

    task = Task(task_id="test_011", goal="Test trust integration")
    task.plan = [
        TaskStep(1, "Test step", [{"tool": "test_tool", "args": {"arg": "value"}}], "Success"),
    ]

    executor = TaskExecutor(
        mock_client, "claude-3-5-sonnet-20241022",
        mock_tool_executor, mock_trust, confirm_callback, mock_halt_check
    )

    with patch.object(executor, '_save_task_state'):
        executor.execute_task(task)

    # Verify tool executor called with confirm_callback (trust integration)
    mock_tool_executor.execute.assert_called_with(
        "test_tool",
        {"arg": "value"},
        iteration=1,
        max_iterations=1,
        confirm_callback=confirm_callback
    )


# =============================================================================
# PERSISTENCE TESTS
# =============================================================================

def test_task_state_saved_after_each_step():
    """Test task state is saved after each step completes"""
    mock_client = Mock()
    mock_tool_executor = Mock()
    mock_trust = Mock()
    mock_confirm = Mock()
    mock_halt_check = Mock(return_value=False)

    mock_client.messages.create.return_value = Mock(content=[Mock(text="PASS")])
    mock_tool_executor.execute.return_value = "Success"

    task = Task(task_id="test_012", goal="Test persistence")
    task.plan = [
        TaskStep(1, "Step 1", [{"tool": "test_tool", "args": {}}], "Success"),
        TaskStep(2, "Step 2", [{"tool": "test_tool", "args": {}}], "Success"),
    ]

    executor = TaskExecutor(
        mock_client, "claude-3-5-sonnet-20241022",
        mock_tool_executor, mock_trust, mock_confirm, mock_halt_check
    )

    with patch.object(executor, '_save_task_state') as mock_save:
        executor.execute_task(task)

    # Should save: initial (running), after step 1, after step 2, final (completed)
    assert mock_save.call_count >= 3


def test_task_state_save_creates_json_file():
    """Test task state is saved as JSON file"""
    task = Task(task_id="test_013", goal="Test JSON save")
    task.plan = [
        TaskStep(1, "Test step", [{"tool": "test_tool", "args": {}}], "Success")
    ]

    executor = TaskExecutor(
        Mock(), "claude-3-5-sonnet-20241022",
        Mock(), Mock(), Mock(), Mock()
    )

    with tempfile.TemporaryDirectory() as tmpdir:
        # Mock state directory
        with patch('soren_tasks.TASKS_STATE_DIR', Path(tmpdir) / "state"):
            executor._save_task_state(task)

            # Check file was created
            state_file = Path(tmpdir) / "state" / f"{task.task_id}.json"
            assert state_file.exists()

            # Check content
            with open(state_file) as f:
                data = json.load(f)
            assert data["task_id"] == task.task_id
            assert data["goal"] == task.goal


# =============================================================================
# FILE LOADING TESTS
# =============================================================================

def test_load_task_from_file_success():
    """Test loading task goal from file"""
    with tempfile.TemporaryDirectory() as tmpdir:
        task_file = Path(tmpdir) / "test_task.md"
        task_file.write_text("Create a test file and verify it exists")

        with patch('soren_tasks.TASK_DIR', Path(tmpdir)):
            goal = load_task_from_file(str(task_file))

        assert goal == "Create a test file and verify it exists"


def test_load_task_from_file_path_traversal_blocked():
    """Test path traversal attack is blocked"""
    with tempfile.TemporaryDirectory() as tmpdir:
        # Try to load file outside tasks directory
        with patch('soren_tasks.TASK_DIR', Path(tmpdir) / "tasks"):
            with pytest.raises(ValueError, match="must be within"):
                load_task_from_file("/etc/passwd")


def test_load_task_from_file_prefix_attack_blocked():
    """Path that only shares prefix with tasks dir should be blocked."""
    with tempfile.TemporaryDirectory() as tmpdir:
        base = Path(tmpdir)
        tasks_dir = base / "tasks"
        tasks_dir.mkdir()
        outside = base / "tasks_evil.md"
        outside.write_text("malicious")

        with patch('soren_tasks.TASK_DIR', tasks_dir):
            with pytest.raises(ValueError, match="must be within"):
                load_task_from_file(str(outside))


def test_load_task_from_file_not_found():
    """Test error when task file doesn't exist"""
    with tempfile.TemporaryDirectory() as tmpdir:
        with patch('soren_tasks.TASK_DIR', Path(tmpdir)):
            with pytest.raises(ValueError, match="not found"):
                load_task_from_file(str(Path(tmpdir) / "nonexistent.md"))


def test_load_task_from_file_empty():
    """Test error when task file is empty"""
    with tempfile.TemporaryDirectory() as tmpdir:
        task_file = Path(tmpdir) / "empty.md"
        task_file.write_text("")

        with patch('soren_tasks.TASK_DIR', Path(tmpdir)):
            with pytest.raises(ValueError, match="empty"):
                load_task_from_file(str(task_file))


# =============================================================================
# MULTI-TOOL STEP TEST
# =============================================================================

def test_task_execution_multiple_tools_per_step():
    """Test step with multiple tool calls"""
    mock_client = Mock()
    mock_tool_executor = Mock()
    mock_trust = Mock()
    mock_confirm = Mock()
    mock_halt_check = Mock(return_value=False)

    mock_client.messages.create.return_value = Mock(content=[Mock(text="PASS")])
    mock_tool_executor.execute.side_effect = ["Result 1", "Result 2"]

    task = Task(task_id="test_014", goal="Test multi-tool step")
    task.plan = [
        TaskStep(
            1,
            "Multi-tool step",
            [
                {"tool": "tool1", "args": {"arg": "val1"}},
                {"tool": "tool2", "args": {"arg": "val2"}},
            ],
            "Both succeed"
        ),
    ]

    executor = TaskExecutor(
        mock_client, "claude-3-5-sonnet-20241022",
        mock_tool_executor, mock_trust, mock_confirm, mock_halt_check
    )

    with patch.object(executor, '_save_task_state'):
        result_task = executor.execute_task(task)

    assert result_task.status == TaskStatus.COMPLETED
    # Both tools should have been called
    assert mock_tool_executor.execute.call_count == 2


def test_step_timeout_passed_to_shell_command():
    """shell_command tool timeout should be clamped to remaining step time budget."""
    mock_client = Mock()
    mock_tool_executor = Mock()
    mock_tool_executor.execute.return_value = ("ok", False)
    mock_trust = Mock()
    mock_confirm = Mock()
    mock_halt_check = Mock(return_value=False)

    mock_client.messages.create.return_value = Mock(content=[Mock(text="PASS")])

    task = Task(task_id="test_015", goal="Test shell timeout budget")
    task.plan = [
        TaskStep(
            1,
            "Run shell command",
            [{"tool": "shell_command", "args": {"command": "echo hi", "timeout": 999}}],
            "Command runs",
        ),
    ]

    executor = TaskExecutor(
        mock_client, "claude-3-5-sonnet-20241022",
        mock_tool_executor, mock_trust, mock_confirm, mock_halt_check
    )

    with patch.object(executor, '_save_task_state'):
        with patch('soren_tasks.time.monotonic', side_effect=[1000.0, 1001.3, 1001.5]):
            result_task = executor.execute_task(task)

    assert result_task.status == TaskStatus.COMPLETED
    called_args = mock_tool_executor.execute.call_args[0][1]
    assert called_args["timeout"] == 298


def test_step_timeout_fails_when_deadline_exceeded_before_tool():
    """Step should fail if timeout budget is already exhausted before tool execution."""
    mock_client = Mock()
    mock_tool_executor = Mock()
    mock_trust = Mock()
    mock_confirm = Mock()
    mock_halt_check = Mock(return_value=False)

    task = Task(task_id="test_016", goal="Timeout fail")
    task.plan = [
        TaskStep(
            1,
            "Expired step",
            [{"tool": "read_file", "args": {"filepath": "x.txt"}}],
            "Should not run",
        ),
    ]

    executor = TaskExecutor(
        mock_client, "claude-3-5-sonnet-20241022",
        mock_tool_executor, mock_trust, mock_confirm, mock_halt_check
    )

    with patch.object(executor, '_save_task_state'):
        # Two attempts: each has start time, then remaining-time check already past deadline.
        with patch('soren_tasks.time.monotonic', side_effect=[1000.0, 1301.0, 2000.0, 2301.0]):
            result_task = executor.execute_task(task)

    assert result_task.status == TaskStatus.FAILED
    assert "exceeded timeout" in result_task.error
    mock_tool_executor.execute.assert_not_called()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
