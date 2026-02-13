# Task Execution — Quick Reference

## Commands

### Execute Task from Description
```
task <description>
```
Example:
```
task Create a file called hello.txt containing "Hello from Soren"
```

### Execute Task from File
```
task file <path>
```
Example:
```
task file tasks/test_task.md
```

### Halt Task Execution
```
halt
```
- Stops execution between steps (not mid-tool-call)
- Task state saved
- Can review progress and decide next action

---

## How It Works

1. **Governor provides goal** → Soren generates execution plan
2. **Plan shown to Governor** → Governor confirms or cancels
3. **Step-by-step execution** → One step at a time
4. **Verification after each step** → Claude verifies success
5. **Retry on failure** → Retry once, then halt if still fails
6. **Report results** → Success, failure, or halted status

---

## Execution Flow

```
You: task <goal>

Soren:
  🎯 Task ID: task_<timestamp>
  📝 Generating plan... ✓

  EXECUTION PLAN:
    Step 1: [description]
      → tool_name
      Verify: [criteria]
    Step 2: [description]
      → tool_name
      Verify: [criteria]

  ⚠️  Proceed? (yes/no): _

→ Type "yes" to execute, "no" to cancel
→ During execution, type "halt" to stop
```

---

## Trust Integration

- Every tool call goes through existing trust system
- If tool requires approval at current trust level, task pauses
- Governor confirms or denies
- Task continues or fails based on response

**Task mode does NOT bypass HITL gates.**

---

## Task Files

Task files live in `tasks/` directory.

Format (simple):
```markdown
Create a file called hello.txt containing "Hello from Soren" and verify it exists.
```

Or (structured):
```markdown
# Task Title

Detailed description of what the task should accomplish.

Can include multiple paragraphs, bullet points, etc.
Soren will use the full content as the task goal.
```

---

## Task State

Task state saved to: `tasks/state/<task_id>.json`

Contains:
- Task ID
- Goal
- Complete plan with all steps
- Step results
- Status (pending/running/completed/failed/halted)
- Timestamps
- Error messages (if any)

Useful for:
- Audit (what did Soren do?)
- Resume (future enhancement)
- Debugging (why did task fail?)

---

## Status Codes

- **PENDING** — Task created, not started
- **RUNNING** — Task executing
- **COMPLETED** — All steps succeeded
- **FAILED** — Step failed after retry
- **HALTED** — Governor stopped execution

---

## Testing

### Run Test Suite
```bash
python3 -m pytest tests/test_tasks.py -v
```

### Run Demo
```bash
./demo_task_execution.sh
```

### Interactive Test
```bash
python3 soren_core.py
You: task Create a file called test.txt with content "Test"
```

---

## Examples

### Simple File Creation
```
task Create a README.md file with project overview
```

### Multi-Step Workflow
```
task Create a Python script that prints "Hello World", make it executable, and run it
```

### Load from File
```
task file tasks/test_task.md
```

### Halt Example
```
You: task Long complex workflow with 10 steps
[Execution starts]
You: halt
[Soren stops between steps, reports progress]
```

---

## Troubleshooting

### "Plan has no steps"
- Claude couldn't generate a valid plan
- Try rephrasing the goal more clearly
- Break complex goals into simpler tasks

### "Task failed at step N"
- Check error message in output
- Review task state file: `tasks/state/<task_id>.json`
- Step may have invalid arguments or impossible goal

### "Task file not found"
- Verify file exists in `tasks/` directory
- Use relative path from project root
- Check file permissions

### "Verification failed after retry"
- Step executed but verification criteria not met
- Review verification criteria (may be too strict)
- Check tool output in task state file

---

## Limits

- **Max steps per plan:** 20 (prevents resource exhaustion)
- **Retry attempts per step:** 1 (prevents infinite loops)
- **Task files:** Must be in `tasks/` directory (security)

---

## What Task Mode Is For

✅ **Use task mode when:**
- Goal requires multiple sequential steps
- Each step can be verified objectively
- You want Soren to work autonomously
- You want audit trail of what was done

❌ **Don't use task mode when:**
- Simple single-action request (just ask normally)
- Complex reasoning/analysis needed
- Open-ended exploration
- Real-time interactive debugging

**Task mode is for execution, not exploration.**

---

## Integration with Existing Features

- Works with all existing tools (read_file, write_file, etc.)
- Respects trust levels
- Integrates with halt monitor
- Logs to standard Soren logs
- Uses same API client and configuration

**No conflicts. Task mode is additive.**

---

**For full details, see:** `TASK_EXECUTION_COMPLETE.md`
