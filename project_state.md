# Soren Project State
Last updated: 2026-02-13 12:50
Last scanned: 2026-02-13 12:50

## Vision
Soren is a sovereignty-oriented AI agent system — a cognitive extension built to serve the Governor's autonomy. It processes information, executes tasks through tools, maintains conversation memory, and operates under a trust system that escalates autonomy through demonstrated competence. Trajectory: distributed cognition with semi-autonomous capability arms (Dissolution Engine, Signal Core, Research Agent).

## Built (verified by scan)
- Module: soren_audit.py — Log parsing and self-audit foundation (Engine 5). [funcs: generate_audit_report, __init__, parse_log_file, get_sessions, format_summary, _parse_jsonl, _parse_human_log, _extract_session_id, _extract_base_date, _parse_data_lines, _build_summary, _compute_duration; classes: LogEntry, SessionSummary, AuditReader]
- Module: soren_config.py — Configuration management for Soren. [funcs: load_yaml_config, parse_cli_args, build_config, __post_init__, validate; classes: SorenConfig]
- Module: soren_context.py — Context window management for Soren. [funcs: estimate_tokens, _content_to_text, estimate_messages_tokens, summarize_conversation, __init__, get_token_estimate, check_and_compress, compression_count; classes: ContextWindowManager]
- Module: soren_core.py — Main entry point for Soren agent. [funcs: is_transient_error, retry_with_backoff, load_system_prompt, handle_list, handle_search, handle_audit, handle_task, handle_resume, summarize_for_resume, inject_resume_summary, inject_resume_messages, run_chat, _end_session, main, __init__, request_halt, should_halt, get_halt_reason, clear, __init__, start_monitoring, stop_monitoring, _monitor_loop, confirm_callback, make_api_call; classes: HaltMonitor, InputMonitor]
- Module: soren_css.py — CSS execution contract and policy controls. [funcs: __init__, confidence_to_uncertainty, route_uncertainty, evaluate_tool_operation, validate_evidence, classify_failure, requires_freshness_check; classes: ClaimType, UncertaintyBand, ActionBand, FailureClass, EvidenceContract, CSSDecision, CSSPolicyEngine]
- Module: soren_engine6.py — Engine 6: Self-Improvement System (MVP). [funcs: __post_init__, __post_init__, __init__, record, get_summary, _save, _load, __init__, get_gap_analysis_prompts, format_findings_for_review, select_findings, should_measure, record_measurement, get_measurement_summary, _save_measurements, _load_measurements; classes: GapFinding, GapAnalysisResult, MeasurementRecord, BlindSpotEntry, BlindSpotTracker, Engine6]
- Module: soren_logging.py — Structured logging for Soren. [funcs: __init__, _write_human_header, log, _write_json, _write_human, _format_human_data, log_paths, __init__, __enter__, __exit__; classes: SorenLogger, Timer]
- Module: soren_persistence.py — Conversation saving, loading, resumption, and search. [funcs: generate_session_id, format_conversation_list, format_search_results, __init__, save, load_latest, load_by_id, list_recent, search, prepare_resumption, _list_files, _load_file, _parse_loaded, _extract_search_text, _find_match_context; classes: ConversationStore]
- Module: soren_policy_feedback.py — Bounded policy feedback loop. [funcs: __init__, _load_state, _save_state, current_policy, propose_patch, record_execution, propose_from_recent_records, apply_patch, _append_proposal, _load_recent_records, _clamp; classes: ExecutionRecord, PolicyPatchProposal, PolicyFeedbackLoop]
- Module: soren_security.py — Pragmatic security for a single-user local AI agent. [funcs: __init__, validate_read, validate_write, validate_list_directory, is_path_allowed, validate_delete, validate_shell_command, _resolve_path, _is_path_in_allowed_roots, _check_blocked_dirs, _validate_content, _check_disk_space, describe_operation; classes: SecurityError, SecurityValidator]
- Module: soren_tasks.py — Soren Task Execution System [funcs: load_task_from_file, generate_task_id, to_dict, from_dict, __init__, _normalize_tools_registry, generate_plan, _call_claude_with_retry, __init__, execute_task, _execute_step, _verify_step, _parse_claim_type, _save_task_state; classes: TaskStatus, StepStatus, TaskStep, Task, TaskPlanner, TaskExecutor]
- Module: soren_tools.py — Tool definitions, execution, and registry for Soren. [funcs: confirm_operation, execute_get_current_time, execute_read_file, execute_write_file, execute_list_directory, execute_delete_file, execute_shell_command, __init__, execute, sort_key; classes: ToolExecutor]
- Module: soren_tribunal.py — CSS Tribunal for multi-specialist conflict adjudication. [funcs: __init__, adjudicate, _check_veto, _axis_scores, _utility_score, _dominates, _pareto_frontier, _confidence_band; classes: SpecialistProposal, TribunalCase, TribunalRuling, CSSTribunal]
- Module: soren_trust.py — Per-operation trust system with confidence scoring. [funcs: success_rate, __init__, _ensure_tool, record_success, record_failure, should_auto_approve, get_confidence, get_summary, format_display, _save, _load; classes: ToolTrustRecord, TrustState, TrustSystem]
- Tools (6): get_current_time, read_file, write_file, list_directory, delete_file, shell_command
- Test suite: 290 tests across 16 files (tests/)
- Root test files: 67 tests across 11 files
- Documentation: docs/ARCHITECTURE.md, docs/ENGINE_6.md, docs/MIGRATION.md, docs/README.md, docs/TESTING_GUIDE.md, docs/TRUST_SYSTEM.md
- Config: config.yaml, .env.example, .gitignore, requirements-dev.txt, soren_system_prompt_v01.txt
- Directories: conversations/ (1 files), docs/ (6 files), logs/ (12 files), tasks/ (2 files), tests/ (17 files), trust_data/ (1 files)


## Active
`soren_tasks.py` exists with `TaskPlanner`, `TaskExecutor`, `Task`, and `TaskStep` classes — but they are completely disconnected from the running agent. There is no way to invoke task execution from the chat loop. `soren_core.py` has `handle_task` and `handle_resume` stubs that were scaffolded but the actual integration path — where Soren receives a task spec, generates a plan, executes steps with tool calls, verifies each step, and reports results — has never been tested end-to-end or wired into the live system. This is the single capability that transforms Soren from "chatbot with tools" into "agent." Every parked item (Signal Core, Research Agent, Dissolution Engine) requires autonomous multi-step task execution.


## Queued (ordered by priority)
(All previous queued items completed — see milestones below.)

## Parked (future ideas, not yet prioritized)
- Signal Core agent: Independent market/data monitoring arm — 2026-02-12
- Research Agent: Cross-domain information gathering arm — 2026-02-12
- Web UI for conversation browsing — 2026-02-12
- Dissolution Engine as separate agent instance — 2026-02-12
- Shell completion for CLI commands — 2026-02-12



## Completed Milestones
- 2026-02-05: Project initialized — Python environment, API key, git repo
- 2026-02-06: First API call + conversation loop — multi-turn chat with Claude working
- 2026-02-07: System prompt engineering — Soren identity and behavioral guidelines active
- 2026-02-08: Production system prompt v1 — Governor-Soren-DE hierarchy, trust levels, five engines
- 2026-02-09: Tool system + agent loop — get_current_time, read_file, write_file, autonomous chaining
- 2026-02-10: Error recovery + HITL — graceful tool failure handling, human approval for dangerous ops
- 2026-02-11: Soren 2.0 deployed — Opus rebuild, modular architecture (8 modules), 138 tests, 3 critical bugs fixed
- 2026-02-12: Direction Agent v2 — intelligent project navigator with codebase scanning and LLM reasoning
- 2026-02-12: Governor halt command — typing "halt" interrupts autonomous tool execution
- 2026-02-12: Context window management — automatic summarization prevents token overflow on long sessions
- 2026-02-12: Shell command tool — secure subprocess execution with blocked-pattern validation
- 2026-02-13: Engine 5 audit command — interactive session analysis from chat loop (audit [N|today|all])
- 2026-02-12: ## Analysis
- 2026-02-13: Soren has 10 modules, 305 tests, 6 tools, and all foundational infrastructure complete. The queue is empty. The parked items are all large multi-day efforts (Signal Core, Research Agent, Web UI). Today is day 34, energy is 8/10 with 5 hours, and yesterday was a scatter day with nothing shipped.
- 2026-02-13: Soren has 10 modules, 318 tests, 6 tools, and all foundational infrastructure. The queue is empty. The parked items are all multi-day efforts (Signal Core, Research Agent, Web UI). Right now Soren can chat, use tools when asked, and chain tool calls — but it cannot receive a structured task specification and execute it autonomously with a plan-act-verify loop. This is the single capability that unlocks every parked item: Signal Core, Research Agent, and Dissolution Engine all require Soren to execute multi-step tasks without Governor hand-holding each tool call. This is also what transforms Soren from "chatbot with tools" into "agent."


## Open Questions
- When should Dissolution Engine become a separate agent vs. internal mode?
- What trust level thresholds warrant automatic promotion?
- How should context window summarization preserve critical conversation context?

## Lessons Learned
- Opus-Gap methodology: Sonnet builds, then analyzes what Opus would improve, then implements those improvements. 80% cost savings, production-grade quality.
- Linear roadmaps break when strategic leaps happen (Opus rebuild jumped ahead of Phase 6). Adaptive planning required.
- Modular architecture pays off immediately — 8 focused modules vs. 1 monolith made testing, debugging, and iteration dramatically easier.
