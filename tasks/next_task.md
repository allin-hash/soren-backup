# Task: Wire Task Execution Into Soren's Chat Loop

## Context
`soren_tasks.py` exists with `TaskPlanner`, `TaskExecutor`, `Task`, and `TaskStep` classes — but they are completely disconnected from the running agent. There is no way to invoke task execution from the chat loop. `soren_core.py` has `handle_task` and `handle_resume` stubs that were scaffolded but the actual integration path — where Soren receives a task spec, generates a plan, executes steps with tool calls, verifies each step, and reports results — has never been tested end-to-end or wired into the live system. This is the single capability that transforms Soren from "chatbot with tools" into "agent." Every parked item (Signal Core, Research Agent, Dissolution Engine) requires autonomous multi-step task execution.

## Task
Wire `soren_tasks.py` into the live agent loop so that `task <description>` or `task --file <path>` from the chat CLI triggers plan generation, step-by-step execution with tool use, per-step verification, and a final summary — with Governor halt capability preserved throughout.

## Files to modify
- `soren_core.py` — `handle_task`, `handle_resume`, and integration into `run_chat`
- `soren_tasks.py` — likely needs fixes/adjustments once hit with real API calls and real tool execution
- `tests/test_task_integration.py` — new file, end-to-end integration tests
- `docs/TASK_SYSTEM.md` — brief usage doc

## Architectural Decisions

**1. Task execution must use the existing ToolExecutor, not bypass it.**
`soren_tasks.py` has `TaskExecutor` which needs to call tools. It must route through the same `ToolExecutor` instance that the chat loop uses, inheriting all security validation, trust recording, and HITL confirmation. Do NOT create a parallel tool execution path. Pass the `ToolExecutor` instance into `TaskExecutor.__init__`.

**2. Halt monitoring must be active during task execution.**
The `HaltMonitor` / `InputMonitor` from `soren_core.py` must remain active during task steps. Between each step, check `should_halt()`. If halted mid-task, save task state (which step completed, which pending) so `handle_resume` can pick it up. The task state file goes in `tasks/` directory using the task ID.

**3. Plan generation goes through Claude, but constrain it.**
`TaskPlanner.generate_plan` should call Claude with a system prompt that outputs structured JSON steps. Each step must have: `description`, `tool_name` (or null for reasoning steps), `tool_input_template`, `verification` (what to check after). Cap plans at 10 steps — if Claude generates more, truncate and warn. This prevents runaway autonomous execution.

**4. Step verification is a separate Claude call, not self-assessed.**
After each tool execution, send the step's expected outcome + actual tool result to Claude and ask for a pass/fail verdict. This is critical — without it, Soren will happily chain broken steps. If a step fails verification, stop execution and report to Governor rather than attempting recovery (recovery is a future enhancement).

**5. handle_task parsing: support both inline and file-based.**
`task refactor the logging module` = inline description, Claude generates the plan. `task --file tasks/my_task.md` = load a task spec file (using `load_task_from_file`). Both paths converge at plan generation.

**6. handle_resume must reconstruct state.**
Load the most recent incomplete task from `tasks/`, show Governor what completed and what's next, and continue from the next pending step. If no incomplete tasks exist, say so.

**7. Do NOT make task execution async or background.**
Tasks run synchronously in the chat loop. The Governor watches output in real-time. Each step prints: step number, description, tool being called, result summary, verification verdict. This is the MVP — background execution is a future concern.

**8. Token budget awareness.**
Each Claude call (planning, verification) consumes tokens. Use the existing `ContextWindowManager` to track. If approaching limits mid-task, summarize completed steps and continue with compressed context rather than crashing.

## Done Criteria
1. `task read the contents of soren_config.py and count the number of functions` executes successfully: generates 2-3 step plan, calls read_file, calls Claude to count, reports answer
2. `halt` typed mid-task stops execution cleanly with state saved
3. `resume` after halt continues from the correct step
4. `task --file tasks/some_spec.md` loads and executes a file-based task
5. All existing tests still pass (no regressions)
6. New integration tests cover: plan generation, step execution, halt/resume, failed verification stops execution
7. Brief `docs/TASK_SYSTEM.md` documents the `task` and `resume` commands
