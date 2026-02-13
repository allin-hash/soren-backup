#!/usr/bin/env python3
"""
DIRECTION AGENT v2 — Intelligent Project Navigator

Three layers:
  Layer 1: Reality Scanner — reads actual soren/ codebase
  Layer 2: Project Ledger — living project_state.md document
  Layer 3: Navigator — LLM-powered reasoning about what's next

Preserves from v1: streak tracking, scatter recovery, energy/hours
filtering, weekly reviews, history, ASCII formatting.
"""

import argparse
import ast
import glob
import json
import os
import re
import sys
from datetime import date, datetime
from pathlib import Path

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

SOREN_DIR = os.path.expanduser("~/Desktop/soren")
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
STATE_FILE = os.path.join(SCRIPT_DIR, "direction_state.json")
LEDGER_FILE = os.path.join(SCRIPT_DIR, "project_state.md")
TASKS_DIR = os.path.join(SCRIPT_DIR, "tasks")
NEXT_TASK_FILE = os.path.join(TASKS_DIR, "next_task.md")
MODEL = "claude-opus-4-6"

# Opus 4.6 pricing per 1M tokens
INPUT_COST_PER_M = 15.0
OUTPUT_COST_PER_M = 75.0

NAVIGATOR_SYSTEM_PROMPT = """\
You are the Direction Agent for the Soren project — an AI agent system \
being built by Governor. Your job is to reason about project state and \
generate the single most logical next step.

You receive:
- Current project_state.md (the full ledger)
- Fresh codebase scan results
- Governor's daily check-in (energy, hours, yesterday's status)
- Any Governor input or questions

Your reasoning process:
1. What exists right now? (from scan)
2. What's the declared direction? (from Active + Queued)
3. Are there dependency gaps? (something queued that requires something not yet built)
4. Are there discrepancies? (state says X but scan says Y)
5. What's the highest-leverage single task given today's energy and hours?

You also answer questions about the project when asked.
You suggest moving Parked items to Queued when their dependencies are met.
You flag when the Queued order should change based on new information.

Do not motivate. Do not inspire. State reality and direction.

CRITICAL REQUIREMENT: Your ENTIRE response must be the task specification. \
No preamble, no conversation, no questions — just the full build instruction. \
Your response is written directly to a task file for execution.

TASK SPEC FORMAT (under 120 lines):
- Context: what exists, what's missing (2-3 sentences)
- Task: what to build (1 sentence)
- Files to modify: list
- Architectural decisions: specific choices and WHY — constraints the \
executor would miss, approaches to avoid, edge cases to handle, \
security considerations. This is where your reasoning matters.
- Done criteria: how to verify completion

Include your reasoning on tricky decisions. Do NOT write implementation \
code or function bodies — the executor handles that. Your job is ensuring \
the executor makes the RIGHT decisions, not writing the code for them.

Hard limit: 120 lines maximum.\
"""


# ===========================================================================
# LAYER 1: REALITY SCANNER
# ===========================================================================


class Scanner:
    """Scans the soren/ directory to detect what actually exists."""

    def __init__(self, soren_dir=SOREN_DIR):
        self.soren_dir = soren_dir

    def scan(self):
        """Full scan. Returns structured dict of codebase state."""
        return {
            "timestamp": datetime.now().isoformat(),
            "modules": self._scan_modules(),
            "tools": self._scan_tools(),
            "tests": self._scan_tests(),
            "docs": self._scan_docs(),
            "config": self._scan_config(),
            "directories": self._scan_directories(),
        }

    # -- Modules -----------------------------------------------------------

    def _scan_modules(self):
        modules = []
        pattern = os.path.join(self.soren_dir, "soren_*.py")
        for f in sorted(glob.glob(pattern)):
            name = os.path.basename(f)
            try:
                size = os.path.getsize(f)
            except OSError:
                size = 0
            desc = self._extract_description(f)
            funcs, classes = self._parse_python_file(f)
            modules.append({
                "file": name,
                "size": size,
                "description": desc,
                "functions": funcs,
                "classes": classes,
            })
        return modules

    # -- Tools (parsed from soren_tools.py) --------------------------------

    def _scan_tools(self):
        tools_path = os.path.join(self.soren_dir, "soren_tools.py")
        if not os.path.exists(tools_path):
            return []
        tools = []
        try:
            with open(tools_path, "r") as f:
                content = f.read()
            # Match "name": "tool_name" patterns in TOOL_SCHEMAS
            for match in re.finditer(r'"name"\s*:\s*"([^"]+)"', content):
                tools.append(match.group(1))
        except OSError:
            pass
        return tools

    # -- Tests -------------------------------------------------------------

    def _scan_tests(self):
        test_files = []

        # tests/ directory
        tests_dir = os.path.join(self.soren_dir, "tests")
        if os.path.isdir(tests_dir):
            for f in sorted(glob.glob(os.path.join(tests_dir, "test_*.py"))):
                name = os.path.basename(f)
                count = self._count_test_functions(f)
                test_files.append({"file": "tests/" + name, "test_count": count})

        # Root-level test files
        for f in sorted(glob.glob(os.path.join(self.soren_dir, "test_*.py"))):
            name = os.path.basename(f)
            count = self._count_test_functions(f)
            test_files.append({"file": name, "test_count": count})

        total = sum(t["test_count"] for t in test_files)
        return {"files": test_files, "total_tests": total}

    # -- Docs --------------------------------------------------------------

    def _scan_docs(self):
        docs_dir = os.path.join(self.soren_dir, "docs")
        if not os.path.isdir(docs_dir):
            return []
        docs = []
        for f in sorted(glob.glob(os.path.join(docs_dir, "*.md"))):
            name = os.path.basename(f)
            try:
                size = os.path.getsize(f)
            except OSError:
                size = 0
            docs.append({"file": "docs/" + name, "size": size})
        return docs

    # -- Config ------------------------------------------------------------

    def _scan_config(self):
        names = [
            "config.yaml",
            ".env.example",
            ".gitignore",
            "requirements-dev.txt",
            "soren_system_prompt_v01.txt",
        ]
        configs = []
        for name in names:
            path = os.path.join(self.soren_dir, name)
            if os.path.exists(path):
                try:
                    size = os.path.getsize(path)
                except OSError:
                    size = 0
                configs.append({"file": name, "size": size})
        return configs

    # -- Directories -------------------------------------------------------

    def _scan_directories(self):
        dirs = []
        try:
            entries = sorted(os.listdir(self.soren_dir))
        except OSError:
            return dirs
        for name in entries:
            path = os.path.join(self.soren_dir, name)
            if os.path.isdir(path) and not name.startswith(".") and name != "__pycache__":
                try:
                    file_count = sum(
                        1
                        for f in os.listdir(path)
                        if os.path.isfile(os.path.join(path, f))
                    )
                except OSError:
                    file_count = 0
                dirs.append({"name": name, "file_count": file_count})
        return dirs

    # -- Helpers -----------------------------------------------------------

    def _extract_description(self, filepath):
        try:
            with open(filepath, "r") as f:
                content = f.read(1000)
            # Try module docstring
            match = re.search(r'"""(.+?)"""', content, re.DOTALL)
            if match:
                first_line = match.group(1).strip().split("\n")[0]
                # Strip module name prefix like "soren_tools.py —"
                if " — " in first_line:
                    return first_line.split(" — ", 1)[1]
                return first_line
            # Try first non-shebang comment
            for line in content.split("\n"):
                stripped = line.strip()
                if stripped.startswith("#") and not stripped.startswith("#!"):
                    return stripped.lstrip("# ").strip()
            return ""
        except OSError:
            return ""

    def _count_test_functions(self, filepath):
        try:
            with open(filepath, "r") as f:
                return sum(1 for line in f if line.strip().startswith("def test_"))
        except OSError:
            return 0

    def _parse_python_file(self, filepath):
        """Parse Python file and extract function/class names. Returns (funcs, classes)."""
        try:
            with open(filepath, "r") as f:
                tree = ast.parse(f.read())
            funcs = [node.name for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)]
            classes = [node.name for node in ast.walk(tree) if isinstance(node, ast.ClassDef)]
            return funcs, classes
        except Exception:
            return [], []

    # -- Summarize for LLM -------------------------------------------------

    def summarize(self, scan_results):
        """Compact text summary for LLM context (token-efficient)."""
        lines = []

        modules = scan_results.get("modules", [])
        if modules:
            lines.append("Modules (%d):" % len(modules))
            for m in modules:
                desc = m.get("description", "")
                desc_part = " — %s" % desc if desc else ""
                lines.append("  %s%s" % (m["file"], desc_part))

        tools = scan_results.get("tools", [])
        if tools:
            lines.append("Tools (%d): %s" % (len(tools), ", ".join(tools)))

        tests = scan_results.get("tests", {})
        total_tests = tests.get("total_tests", 0)
        test_files = tests.get("files", [])
        if test_files:
            lines.append(
                "Tests: %d total across %d files" % (total_tests, len(test_files))
            )

        docs = scan_results.get("docs", [])
        if docs:
            lines.append("Docs: %s" % ", ".join(d["file"] for d in docs))

        configs = scan_results.get("config", [])
        if configs:
            lines.append("Config: %s" % ", ".join(c["file"] for c in configs))

        dirs = scan_results.get("directories", [])
        if dirs:
            parts = ["%s/ (%d files)" % (d["name"], d["file_count"]) for d in dirs]
            lines.append("Dirs: %s" % ", ".join(parts))

        return "\n".join(lines)

    # -- Discrepancy check -------------------------------------------------

    def check_discrepancies(self, scan_results, ledger_content):
        """Compare scan against ledger Built section. Return list of issues."""
        issues = []
        built_section = ""
        match = re.search(
            r"## Built \(verified by scan\)\s*\n(.*?)(?=\n## |\Z)",
            ledger_content,
            re.DOTALL,
        )
        if match:
            built_section = match.group(1)

        # Check modules mentioned in ledger but missing from scan
        scanned_modules = {m["file"] for m in scan_results.get("modules", [])}
        for m_match in re.finditer(r"Module:\s*(\S+\.py)", built_section):
            mod_name = m_match.group(1)
            if mod_name not in scanned_modules:
                issues.append("MISSING: %s listed in ledger but not found on disk" % mod_name)

        # Check modules on disk but not in ledger
        for mod in scanned_modules:
            if mod not in built_section:
                issues.append("UNTRACKED: %s exists on disk but not in ledger" % mod)

        # Check tools
        scanned_tools = set(scan_results.get("tools", []))
        for t_match in re.finditer(r"(?:Tool|tool)s?:\s*(.+)", built_section):
            listed_tools_text = t_match.group(1)
            for tool_name in re.findall(r"[a-z_]+", listed_tools_text):
                if len(tool_name) > 3 and tool_name not in scanned_tools:
                    issues.append(
                        "MISSING TOOL: %s listed in ledger but not found in soren_tools.py"
                        % tool_name
                    )

        return issues


# ===========================================================================
# LAYER 2: PROJECT LEDGER
# ===========================================================================


class Ledger:
    """Reads and writes project_state.md — the living project document."""

    TEMPLATE = """\
# Soren Project State
Last updated: {timestamp}
Last scanned: {timestamp}

## Vision
Soren is a sovereignty-oriented AI agent system — a cognitive extension \
built to serve the Governor's autonomy. It processes information, executes \
tasks through tools, maintains conversation memory, and operates under a \
trust system that escalates autonomy through demonstrated competence. \
Trajectory: distributed cognition with semi-autonomous capability arms \
(Dissolution Engine, Signal Core, Research Agent).

## Built (verified by scan)
{built_section}

## Active
No active task.

## Queued (ordered by priority)
1. Build formal self-audit tool — Engine 5 as executable code, not just a prompt section. Governor can type "audit" and get structured analysis of Soren's actions, decisions, and patterns from logs. Depends on: logging system (exists). Complexity: high.
2. Implement Governor halt command — typing "halt" during autonomous execution immediately stops all tool calls and returns control. Depends on: agent loop (exists). Complexity: medium.
3. Context window management — when conversation exceeds token limit, summarize older messages and inject summary. Prevents crashes on long sessions. Depends on: conversation persistence (exists). Complexity: high.
4. Expand tool set — add tools for shell command execution, web fetching, code analysis. Each tool extends Soren's reach. Depends on: tool infrastructure (exists). Complexity: medium per tool.

## Parked (future ideas, not yet prioritized)
- Signal Core agent: Independent market/data monitoring arm — {today}
- Research Agent: Cross-domain information gathering arm — {today}
- Web UI for conversation browsing — {today}
- Dissolution Engine as separate agent instance — {today}
- Shell completion for CLI commands — {today}

## Completed Milestones
- 2026-02-05: Project initialized — Python environment, API key, git repo
- 2026-02-06: First API call + conversation loop — multi-turn chat with Claude working
- 2026-02-07: System prompt engineering — Soren identity and behavioral guidelines active
- 2026-02-08: Production system prompt v1 — Governor-Soren-DE hierarchy, trust levels, five engines
- 2026-02-09: Tool system + agent loop — get_current_time, read_file, write_file, autonomous chaining
- 2026-02-10: Error recovery + HITL — graceful tool failure handling, human approval for dangerous ops
- 2026-02-11: Soren 2.0 deployed — Opus rebuild, modular architecture (8 modules), 138 tests, 3 critical bugs fixed
- 2026-02-12: Direction Agent v2 — intelligent project navigator with codebase scanning and LLM reasoning

## Open Questions
- When should Dissolution Engine become a separate agent vs. internal mode?
- What trust level thresholds warrant automatic promotion?
- How should context window summarization preserve critical conversation context?

## Lessons Learned
- Opus-Gap methodology: Sonnet builds, then analyzes what Opus would improve, then implements those improvements. 80% cost savings, production-grade quality.
- Linear roadmaps break when strategic leaps happen (Opus rebuild jumped ahead of Phase 6). Adaptive planning required.
- Modular architecture pays off immediately — 8 focused modules vs. 1 monolith made testing, debugging, and iteration dramatically easier.
"""

    def __init__(self, filepath=LEDGER_FILE):
        self.filepath = filepath

    def exists(self):
        return os.path.exists(self.filepath)

    def load(self):
        if not self.exists():
            return ""
        try:
            with open(self.filepath, "r") as f:
                return f.read()
        except OSError:
            return ""

    def save(self, content):
        with open(self.filepath, "w") as f:
            f.write(content)

    def create_initial(self, scan_results):
        """Create project_state.md from first scan."""
        built = self._format_built(scan_results)
        today = date.today().isoformat()
        now = datetime.now().strftime("%Y-%m-%d %H:%M")
        content = self.TEMPLATE.format(
            timestamp=now,
            built_section=built,
            today=today,
        )
        self.save(content)
        return content

    def get_section(self, heading):
        """Extract content under a ## heading."""
        content = self.load()
        pattern = r"## %s\s*\n(.*?)(?=\n## |\Z)" % re.escape(heading)
        match = re.search(pattern, content, re.DOTALL)
        if match:
            return match.group(1).strip()
        return ""

    def update_section(self, heading, new_body):
        """Replace content under a ## heading."""
        content = self.load()
        pattern = r"(## %s\s*\n).*?(?=\n## |\Z)" % re.escape(heading)
        replacement = r"\g<1>%s\n\n" % new_body.replace("\\", "\\\\")
        updated = re.sub(pattern, replacement, content, count=1, flags=re.DOTALL)
        # Update timestamp
        updated = re.sub(
            r"Last updated: .+",
            "Last updated: %s" % datetime.now().strftime("%Y-%m-%d %H:%M"),
            updated,
            count=1,
        )
        self.save(updated)

    def update_built_from_scan(self, scan_results):
        """Refresh Built section from scan results."""
        built = self._format_built(scan_results)
        self.update_section("Built (verified by scan)", built)
        # Also update scan timestamp
        content = self.load()
        content = re.sub(
            r"Last scanned: .+",
            "Last scanned: %s" % datetime.now().strftime("%Y-%m-%d %H:%M"),
            content,
            count=1,
        )
        self.save(content)

    def append_to_section(self, heading, line):
        """Append a line to a section."""
        current = self.get_section(heading)
        if current and current != "No active task.":
            new_body = current + "\n" + line
        else:
            new_body = line
        self.update_section(heading, new_body)

    def set_active(self, task_description):
        """Set the Active task."""
        self.update_section("Active", task_description)

    def complete_active(self):
        """Move Active task to Completed Milestones."""
        active = self.get_section("Active")
        if active and active != "No active task.":
            milestone = "- %s: %s" % (date.today().isoformat(), active)
            self.append_to_section("Completed Milestones", milestone)
            self.update_section("Active", "No active task.")

    def add_parked(self, idea, context=""):
        """Add item to Parked section."""
        today = date.today().isoformat()
        if context:
            line = "- %s: %s — %s" % (idea, context, today)
        else:
            line = "- %s — %s" % (idea, today)
        self.append_to_section("Parked (future ideas, not yet prioritized)", line)

    def add_queued(self, task, priority=None):
        """Add or insert into Queued section."""
        current = self.get_section("Queued (ordered by priority)")
        lines = [l for l in current.split("\n") if l.strip()] if current else []

        if priority is not None and 1 <= priority <= len(lines) + 1:
            lines.insert(priority - 1, task)
        else:
            lines.append(task)

        # Renumber
        numbered = []
        for i, line in enumerate(lines):
            # Strip existing number prefix
            cleaned = re.sub(r"^\d+\.\s*", "", line)
            numbered.append("%d. %s" % (i + 1, cleaned))

        self.update_section("Queued (ordered by priority)", "\n".join(numbered))

    def remove_queued(self, position):
        """Remove item at position from Queued, return its text."""
        current = self.get_section("Queued (ordered by priority)")
        lines = [l for l in current.split("\n") if l.strip()] if current else []
        if 1 <= position <= len(lines):
            removed = lines.pop(position - 1)
            # Renumber
            numbered = []
            for i, line in enumerate(lines):
                cleaned = re.sub(r"^\d+\.\s*", "", line)
                numbered.append("%d. %s" % (i + 1, cleaned))
            self.update_section(
                "Queued (ordered by priority)",
                "\n".join(numbered) if numbered else "No tasks queued.",
            )
            return re.sub(r"^\d+\.\s*", "", removed)
        return None

    def _format_built(self, scan_results):
        """Format Built section from scan data."""
        lines = []

        for m in scan_results.get("modules", []):
            desc = " — %s" % m["description"] if m["description"] else ""
            funcs = m.get("functions", [])
            classes = m.get("classes", [])

            # Format function/class metadata
            parts = []
            if funcs:
                parts.append("funcs: %s" % ", ".join(funcs))
            if classes:
                parts.append("classes: %s" % ", ".join(classes))

            meta = " [%s]" % "; ".join(parts) if parts else ""
            lines.append("- Module: %s%s%s" % (m["file"], desc, meta))

        tools = scan_results.get("tools", [])
        if tools:
            lines.append("- Tools (%d): %s" % (len(tools), ", ".join(tools)))

        tests = scan_results.get("tests", {})
        total = tests.get("total_tests", 0)
        files = tests.get("files", [])
        if files:
            # Separate formal test suite from root test files
            suite_files = [f for f in files if f["file"].startswith("tests/")]
            root_files = [f for f in files if not f["file"].startswith("tests/")]
            suite_total = sum(f["test_count"] for f in suite_files)
            if suite_files:
                lines.append(
                    "- Test suite: %d tests across %d files (tests/)"
                    % (suite_total, len(suite_files))
                )
            if root_files:
                root_total = sum(f["test_count"] for f in root_files)
                lines.append(
                    "- Root test files: %d tests across %d files"
                    % (root_total, len(root_files))
                )

        docs = scan_results.get("docs", [])
        if docs:
            lines.append(
                "- Documentation: %s" % ", ".join(d["file"] for d in docs)
            )

        configs = scan_results.get("config", [])
        if configs:
            lines.append("- Config: %s" % ", ".join(c["file"] for c in configs))

        dirs = scan_results.get("directories", [])
        if dirs:
            parts = [
                "%s/ (%d files)" % (d["name"], d["file_count"]) for d in dirs
            ]
            lines.append("- Directories: %s" % ", ".join(parts))

        return "\n".join(lines)


# ===========================================================================
# LAYER 3: NAVIGATOR (LLM-powered reasoning)
# ===========================================================================


class Navigator:
    """Uses Claude to reason about project state and generate direction."""

    def __init__(self):
        self.client = None
        self.available = False
        self._init_client()

    def _init_client(self):
        try:
            from dotenv import load_dotenv

            env_path = os.path.join(SOREN_DIR, ".env")
            if os.path.exists(env_path):
                load_dotenv(env_path)
            else:
                load_dotenv()

            import anthropic

            api_key = os.environ.get("ANTHROPIC_API_KEY", "")
            if not api_key:
                return
            self.client = anthropic.Anthropic(api_key=api_key)
            self.available = True
        except ImportError:
            pass

    def get_task(self, scan_summary, ledger_content, checkin_data):
        """Get next task recommendation. Returns (text, cost) or None."""
        if not self.available:
            return None

        user_msg = (
            "## Project Ledger\n%s\n\n"
            "## Codebase Scan (fresh)\n%s\n\n"
            "## Today's Check-in\n%s\n\n"
            "## Task Request\n"
            "Based on the above, what is the single most logical next task? "
            "Be specific: what file, what function, what capability. "
            "Include: why this task, what it unblocks, what 'done' looks like."
        ) % (ledger_content, scan_summary, json.dumps(checkin_data, indent=2))

        return self._call(NAVIGATOR_SYSTEM_PROMPT, [{"role": "user", "content": user_msg}])

    def classify_update(self, message, ledger_content):
        """Classify an --update message into the right ledger section.
        Returns dict with 'section' and 'formatted_line'."""
        if not self.available:
            return None

        prompt = (
            "You manage a project ledger for the Soren project. "
            "Classify this update into the correct section and format it.\n\n"
            "Current ledger:\n%s\n\n"
            "Update message: \"%s\"\n\n"
            "Respond in EXACTLY this JSON format (no markdown, no code blocks):\n"
            '{"section": "<section heading>", "formatted_line": "<the line to add>"}\n\n'
            "Valid sections (do NOT use 'Built (verified by scan)' — that section is managed by the scanner):\n"
            "- Completed Milestones\n"
            "- Lessons Learned\n"
            "- Open Questions\n"
            "- Parked (future ideas, not yet prioritized)\n"
            "- Queued (ordered by priority)\n"
        ) % (ledger_content, message)

        result = self._call(
            "You classify project updates. Respond only with JSON.",
            [{"role": "user", "content": prompt}],
            max_tokens=256,
        )
        if not result:
            return None

        text, cost = result
        try:
            # Strip any markdown code fences
            cleaned = re.sub(r"```json\s*|\s*```", "", text).strip()
            parsed = json.loads(cleaned)
            parsed["cost"] = cost
            return parsed
        except (json.JSONDecodeError, KeyError):
            return None

    def enrich_parked(self, idea, ledger_content):
        """Add context to a parked idea. Returns (context_string, cost) or None."""
        if not self.available:
            return None

        prompt = (
            "Given the current project state, add brief context (1-2 sentences) "
            "for this parked idea. What might it depend on? Why might it matter?\n\n"
            "Project:\n%s\n\n"
            "Parked idea: \"%s\"\n\n"
            "Respond with ONLY the context sentence(s). No labels, no formatting."
        ) % (ledger_content, idea)

        return self._call(
            "You provide brief context for project ideas. Be concise.",
            [{"role": "user", "content": prompt}],
            max_tokens=128,
        )

    def validate_queue(self, task, ledger_content):
        """Check if a queued task makes sense given current state.
        Returns (assessment_text, cost) or None."""
        if not self.available:
            return None

        prompt = (
            "Given the current project state, does this task make sense to queue?\n\n"
            "Project:\n%s\n\n"
            "Proposed task: \"%s\"\n\n"
            "Check: Are dependencies met? Is it redundant with something already built or queued?\n"
            "Respond with: VALID or PARK, followed by one sentence explaining why."
        ) % (ledger_content, task)

        return self._call(
            "You validate project task readiness. Be direct.",
            [{"role": "user", "content": prompt}],
            max_tokens=128,
        )

    def weekly_review(self, scan_summary, ledger_content, history_text):
        """Generate weekly review with parked item suggestions.
        Returns (review_text, cost) or None."""
        if not self.available:
            return None

        prompt = (
            "Weekly review. Analyze:\n\n"
            "## Project Ledger\n%s\n\n"
            "## Current Scan\n%s\n\n"
            "## Recent History\n%s\n\n"
            "Do three things:\n"
            "1. Review Parked items — any whose dependencies are now met? Suggest promoting to Queued.\n"
            "2. Review Queued order — should priorities change based on this week's progress?\n"
            "3. Summarize trajectory: velocity, direction, concerns.\n\n"
            "Be concise. No motivation. State reality."
        ) % (ledger_content, scan_summary, history_text)

        return self._call(
            NAVIGATOR_SYSTEM_PROMPT,
            [{"role": "user", "content": prompt}],
            max_tokens=4096,
        )

    def chat(self, conversation, scan_summary, ledger_content):
        """Interactive chat. Returns (response_text, cost) or None."""
        if not self.available:
            return None

        system = (
            "%s\n\n"
            "Current project state:\n%s\n\n"
            "Latest codebase scan:\n%s"
        ) % (NAVIGATOR_SYSTEM_PROMPT, ledger_content, scan_summary)

        return self._call(system, conversation)

    def _call(self, system, messages, max_tokens=16000):
        """Make API call. Returns (text, cost) or None."""
        try:
            response = self.client.messages.create(
                model=MODEL,
                max_tokens=max_tokens,
                system=system,
                messages=messages,
            )
            text = response.content[0].text
            cost = self._calculate_cost(response.usage)
            return text, cost
        except Exception as e:
            print("\n  API error: %s" % str(e)[:100])
            return None

    def _calculate_cost(self, usage):
        input_cost = (usage.input_tokens / 1_000_000) * INPUT_COST_PER_M
        output_cost = (usage.output_tokens / 1_000_000) * OUTPUT_COST_PER_M
        return input_cost + output_cost


# ===========================================================================
# STATE MANAGEMENT (preserved from v1)
# ===========================================================================


def default_state():
    return {
        "day_number": 0,
        "start_date": date.today().isoformat(),
        "current_phase": "active",
        "consecutive_scatter_days": 0,
        "consecutive_completion_days": 0,
        "total_completed": 0,
        "total_scattered": 0,
        "total_skipped": 0,
        "completed_task_ids": [],
        "skipped_task_ids": [],
        "history": [],
        "yesterday_task": None,
        "yesterday_status": None,
        "total_api_cost": 0.0,
    }


def load_state():
    if not os.path.exists(STATE_FILE):
        return None
    try:
        with open(STATE_FILE, "r") as f:
            return json.load(f)
    except (json.JSONDecodeError, IOError):
        print("\n  WARNING: State file is corrupted.")
        choice = input("  Reset state and start fresh? (y/n): ").strip().lower()
        if choice == "y":
            return None
        print("  Exiting. Fix direction_state.json manually or delete it.")
        sys.exit(1)


def save_state(state):
    with open(STATE_FILE, "w") as f:
        json.dump(state, f, indent=2)


def migrate_state(state):
    """Ensure all expected keys exist (handles v1 → v2 migration)."""
    if "total_api_cost" not in state:
        state["total_api_cost"] = 0.0
    if "current_phase" not in state or isinstance(state["current_phase"], int):
        state["current_phase"] = "active"
    return state


# ===========================================================================
# DISPLAY HELPERS
# ===========================================================================


def banner(state):
    day = state["day_number"]
    streak = state["consecutive_completion_days"]
    scattered = state["consecutive_scatter_days"]

    if day <= 90:
        day_label = "Day %d of 90" % day
    else:
        day_label = "Day %d (beyond 90-day target)" % day

    print()
    print("=" * 55)
    print("  DIRECTION AGENT v2 — %s" % day_label)
    print("  Streak: %d consecutive / %d scattered" % (streak, scattered))
    if state.get("total_api_cost", 0) > 0:
        print("  Total API cost: $%.4f" % state["total_api_cost"])
    print("=" * 55)


def display_scan(scan_results, scanner):
    print()
    print("=" * 55)
    print("  CODEBASE SCAN")
    print("=" * 55)
    print()
    summary = scanner.summarize(scan_results)
    for line in summary.split("\n"):
        print("  %s" % line)
    print()
    print("=" * 55)


def display_discrepancies(issues):
    if not issues:
        return
    print()
    print("  DISCREPANCIES FOUND:")
    for issue in issues:
        print("  ! %s" % issue)
    print()


def write_task_file(response_text):
    """Write the full LLM response to tasks/next_task.md. Returns line count."""
    os.makedirs(TASKS_DIR, exist_ok=True)
    content = response_text.strip() + "\n"
    with open(NEXT_TASK_FILE, "w") as f:
        f.write(content)
    return content.count("\n")


def summarize_task(task_text, max_lines=3):
    """Extract first few non-empty lines as a short summary."""
    lines = []
    for line in task_text.strip().split("\n"):
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            lines.append(stripped)
        if len(lines) >= max_lines:
            break
    return lines


def display_task(task_text, cost=None):
    print()
    print("=" * 55)
    print("  TODAY'S DIRECTION")
    print("=" * 55)
    print()
    for line in summarize_task(task_text):
        # Word-wrap at 50 chars
        while len(line) > 50:
            split_at = line[:50].rfind(" ")
            if split_at == -1:
                split_at = 50
            print("  %s" % line[:split_at])
            line = line[split_at:].lstrip()
        print("  %s" % line)
    print()
    if cost is not None:
        print("  [API cost: $%.4f]" % cost)
    print()
    print("  --- PASTE TO CLAUDE CODE ---")
    print("  Read and execute tasks/next_task.md")
    print("  --- END ---")
    print()
    print("=" * 55)
    print()


def display_scatter_task(scatter_days):
    print()
    print("=" * 55)
    print("  TODAY'S DIRECTION")
    print("=" * 55)
    print()
    if scatter_days >= 5:
        print("  Task: Open terminal. Type 'cd soren'. Type 'ls'.")
        print("        Close terminal.")
        print("  Time: 0.1 hours")
        print("  Five days. The only task: open terminal, cd into")
        print("  soren/, type ls. That counts. The hardest part")
        print("  is starting.")
    elif scatter_days >= 3:
        print("  Task: Open soren/. Read one file you wrote.")
        print("  Time: 0.2 hours")
        print("  Three days off track. Activation energy is the")
        print("  enemy. Open the directory, read one file. That's")
        print("  success. Momentum over progress.")
    else:
        print("  Task: Pick the smallest queued item and start.")
        print("  Time: 0.5 hours")
        print("  Yesterday was noise. Smallest possible step back in.")
    print()
    print("=" * 55)
    print()


def show_history(state):
    history = state.get("history", [])
    if not history:
        print("\n  No history yet.\n")
        return
    last_7 = history[-7:]
    print()
    print("=== LAST %d DAYS ===" % len(last_7))
    for entry in last_7:
        status_icon = {
            "done": "[X]",
            "partial": "[/]",
            "nothing": "[ ]",
            "skip": "[-]",
        }.get(entry.get("status", ""), "[?]")
        task_short = entry.get("task_assigned", "?")
        if len(task_short) > 50:
            task_short = task_short[:50] + "..."
        print(
            "  %s %s  %s  (e:%s h:%s)"
            % (
                entry.get("date", "?"),
                status_icon,
                task_short,
                entry.get("energy", "?"),
                entry.get("hours_available", "?"),
            )
        )
    print("====================")
    print()


def weekly_summary_text(state):
    """Build text summary of last 7 days for LLM context."""
    history = state.get("history", [])
    last_7 = history[-7:] if len(history) >= 7 else history
    lines = []
    for h in last_7:
        lines.append(
            "%s: %s — %s (energy: %s, hours: %s)"
            % (
                h.get("date", "?"),
                h.get("status", "?"),
                h.get("task_assigned", "?")[:60],
                h.get("energy", "?"),
                h.get("hours_available", "?"),
            )
        )
    return "\n".join(lines) if lines else "No history."


def print_weekly_stats(state):
    """Print basic weekly stats (non-LLM)."""
    history = state.get("history", [])
    last_7 = history[-7:] if len(history) >= 7 else history
    days_completed = sum(1 for h in last_7 if h.get("status") == "done")
    days_scattered = sum(1 for h in last_7 if h.get("status") == "nothing")
    active_days = sum(
        1 for h in last_7 if h.get("status") in ("done", "partial")
    )
    velocity = (
        "%.1f tasks/active day" % (days_completed / active_days)
        if active_days > 0
        else "0"
    )

    print()
    print("=== WEEKLY STATS ===")
    print("  Completed: %d/7 days" % days_completed)
    print("  Scattered: %d/7 days" % days_scattered)
    print("  Velocity:  %s" % velocity)
    print("====================")


# ===========================================================================
# INPUT HELPERS
# ===========================================================================


def ask_status():
    valid = ("done", "partial", "nothing", "skip", "history")
    while True:
        raw = input("  > ").strip().lower()
        if raw in valid:
            return raw
        print("  Enter: done / partial / nothing / skip / history")


def ask_energy():
    while True:
        raw = input("  > ").strip()
        try:
            val = int(raw)
            if 1 <= val <= 10:
                return val
        except ValueError:
            pass
        print("  Enter a number 1-10.")


def ask_hours():
    while True:
        raw = input("  > ").strip()
        try:
            val = float(raw)
            if 0.5 <= val <= 8:
                return val
        except ValueError:
            pass
        print("  Enter a number 0.5-8.")


# ===========================================================================
# INTERACTIVE MODE
# ===========================================================================


def interactive_mode(navigator, scanner, scan_results, ledger):
    """Drop into conversation with the navigator."""
    if not navigator.available:
        print("\n  Navigator unavailable (no API key). Cannot enter interactive mode.")
        return

    scan_summary = scanner.summarize(scan_results)
    ledger_content = ledger.load()
    conversation = []

    print()
    print("  Entering interactive mode. Type 'exit' or 'quit' to leave.")
    print("  You can ask questions, park ideas, or discuss direction.")
    print()

    while True:
        try:
            user_input = input("  Direction > ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\n")
            break

        if not user_input:
            continue
        if user_input.lower() in ("exit", "quit"):
            break

        # Handle inline commands
        if user_input.lower().startswith("park:"):
            idea = user_input[5:].strip()
            if idea:
                _handle_park(idea, navigator, ledger)
            continue

        conversation.append({"role": "user", "content": user_input})

        result = navigator.chat(conversation, scan_summary, ledger_content)
        if result:
            text, cost = result
            print()
            for line in text.split("\n"):
                print("  %s" % line)
            print()
            print("  [cost: $%.4f]" % cost)
            print()
            conversation.append({"role": "assistant", "content": text})
        else:
            print("\n  (Navigator unavailable)\n")
            conversation.pop()  # Remove unanswered user msg

    print("  Exiting interactive mode.")


# ===========================================================================
# COMMAND HANDLERS
# ===========================================================================


def _handle_park(idea, navigator, ledger):
    """Park an idea with optional LLM enrichment."""
    ledger_content = ledger.load()
    context = ""
    cost = 0

    result = navigator.enrich_parked(idea, ledger_content)
    if result:
        context, cost = result

    ledger.add_parked(idea, context)
    print("\n  Parked: %s" % idea)
    if context:
        print("  Context: %s" % context)
    if cost > 0:
        print("  [cost: $%.4f]" % cost)
    print()


def _handle_queue(task, priority, navigator, ledger):
    """Queue a task with validation."""
    ledger_content = ledger.load()

    # Validate via LLM
    result = navigator.validate_queue(task, ledger_content)
    if result:
        assessment, cost = result
        if assessment.upper().startswith("PARK"):
            print("\n  Navigator suggests parking instead:")
            print("  %s" % assessment)
            print("  [cost: $%.4f]" % cost)
            confirm = input("\n  Queue anyway? (y/n): ").strip().lower()
            if confirm != "y":
                ledger.add_parked(task)
                print("  Parked instead.")
                return
        else:
            print("\n  Validated: %s" % assessment)
            print("  [cost: $%.4f]" % cost)

    ledger.add_queued(task, priority)
    pos = priority if priority else "end"
    print("  Queued at position %s: %s" % (pos, task))
    print()


def _handle_update(message, navigator, ledger):
    """Classify and apply an update."""
    ledger_content = ledger.load()

    result = navigator.classify_update(message, ledger_content)
    if result:
        section = result.get("section", "")
        line = result.get("formatted_line", "")
        cost = result.get("cost", 0)

        if section and line:
            ledger.append_to_section(section, line)
            print("\n  Added to '%s':" % section)
            print("  %s" % line)
            if cost > 0:
                print("  [cost: $%.4f]" % cost)
        else:
            print("\n  Could not classify update. Adding to Lessons Learned.")
            ledger.append_to_section(
                "Lessons Learned", "- %s — %s" % (message, date.today().isoformat())
            )
    else:
        # Fallback: no LLM available, add to Lessons Learned
        ledger.append_to_section(
            "Lessons Learned", "- %s — %s" % (message, date.today().isoformat())
        )
        print("\n  Added to Lessons Learned (no LLM available for classification):")
        print("  - %s" % message)
    print()


# ===========================================================================
# DAILY FLOW
# ===========================================================================


def daily_flow(state, scanner, ledger, navigator):
    """Main daily check-in flow."""
    first_run = state["day_number"] == 0

    # Increment day
    state["day_number"] += 1

    # 1. Scan
    scan_results = scanner.scan()
    scan_summary = scanner.summarize(scan_results)

    # 2. Update ledger Built section from scan
    if ledger.exists():
        ledger.update_built_from_scan(scan_results)
    else:
        ledger.create_initial(scan_results)
        print("\n  Created initial project_state.md")

    # 3. Check discrepancies
    ledger_content = ledger.load()
    issues = scanner.check_discrepancies(scan_results, ledger_content)

    # 4. Show banner
    banner(state)

    # 5. Show scan summary
    display_scan(scan_results, scanner)

    # 6. Show discrepancies
    display_discrepancies(issues)

    # 7. Weekly review trigger
    is_weekly = state["day_number"] > 1 and (state["day_number"] - 1) % 7 == 0
    if is_weekly:
        print_weekly_stats(state)
        # LLM weekly review
        history_text = weekly_summary_text(state)
        result = navigator.weekly_review(scan_summary, ledger_content, history_text)
        if result:
            text, cost = result
            state["total_api_cost"] = state.get("total_api_cost", 0) + cost
            print()
            print("=== WEEKLY REVIEW (Navigator) ===")
            for line in text.split("\n"):
                print("  %s" % line)
            print()
            print("  [cost: $%.4f]" % cost)
            print("=================================")
            print()

    # 8. Yesterday's status
    yesterday_status = None

    if first_run:
        print("\n  First day. No yesterday to report.\n")
    else:
        yt = state.get("yesterday_task")
        if yt:
            task_display = yt if len(yt) <= 60 else yt[:60] + "..."
            print("\n  Yesterday's target: %s" % task_display)
        else:
            print("\n  Yesterday's target: (none recorded)")

        print("\n  ? Status: (done / partial / nothing / skip)")
        status_input = ask_status()

        if status_input == "history":
            show_history(state)
            print("  ? Status: (done / partial / nothing / skip)")
            status_input = ask_status()

        yesterday_status = status_input

        # Apply
        if yesterday_status == "done":
            state["consecutive_completion_days"] += 1
            state["consecutive_scatter_days"] = 0
            state["total_completed"] += 1
            # Move Active to Completed Milestones
            ledger.complete_active()

        elif yesterday_status == "nothing":
            state["consecutive_scatter_days"] += 1
            state["consecutive_completion_days"] = 0
            state["total_scattered"] += 1

        elif yesterday_status == "partial":
            state["consecutive_completion_days"] = 0
            state["consecutive_scatter_days"] = 0

        elif yesterday_status == "skip":
            state["consecutive_completion_days"] = 0
            state["consecutive_scatter_days"] = 0
            state["total_skipped"] = state.get("total_skipped", 0) + 1

    # 9. Scatter recovery check
    if yesterday_status == "nothing" and state["consecutive_scatter_days"] >= 3:
        display_scatter_task(state["consecutive_scatter_days"])
        task_text = "Re-engage: open soren/, read one file. That's it."
        state["yesterday_task"] = task_text
        state["history"].append({
            "date": date.today().isoformat(),
            "task_assigned": task_text,
            "phase": "scatter-recovery",
            "status": yesterday_status if yesterday_status else "first",
            "energy": 0,
            "hours_available": 0,
        })
        save_state(state)
        # Offer interactive mode
        _offer_interactive(navigator, scanner, scan_results, ledger)
        return

    # 10. Energy and hours
    print("  ? Energy level (1-10):")
    energy = ask_energy()

    print("\n  ? Available deep work hours (0.5-8):")
    hours = ask_hours()

    checkin_data = {
        "energy": energy,
        "hours_available": hours,
        "yesterday_status": yesterday_status,
        "streak": state["consecutive_completion_days"],
        "scatter_days": state["consecutive_scatter_days"],
        "day_number": state["day_number"],
    }

    # 11. Get task from Navigator (LLM)
    result = navigator.get_task(scan_summary, ledger_content, checkin_data)

    if result:
        task_text, cost = result
        state["total_api_cost"] = state.get("total_api_cost", 0) + cost
        line_count = write_task_file(task_text)

        # Warn if task spec exceeds target length
        if line_count > 150:
            print()
            print("  WARNING: Task spec is %d lines. Target is under 120." % line_count)
            print("  Navigator prompt may need tightening.")
            print()

        display_task(task_text, cost)

        # Extract first actionable line for state tracking
        summary_lines = summarize_task(task_text, max_lines=1)
        first_line = summary_lines[0] if summary_lines else task_text.strip().split("\n")[0]
        state["yesterday_task"] = first_line
        ledger.set_active(first_line)
    else:
        # Fallback: show top queued item
        queued = ledger.get_section("Queued (ordered by priority)")
        if queued:
            first_queued = queued.split("\n")[0] if queued else "No tasks queued."
            print()
            print("  Navigator unavailable. Falling back to Queued:")
            print("  %s" % first_queued)
            print()
            state["yesterday_task"] = first_queued
        else:
            print("\n  No tasks available and navigator offline.\n")
            state["yesterday_task"] = None

    # 12. Record history
    state["history"].append({
        "date": date.today().isoformat(),
        "task_assigned": state.get("yesterday_task", ""),
        "phase": "active",
        "status": yesterday_status if yesterday_status else "first",
        "energy": energy,
        "hours_available": hours,
    })

    save_state(state)

    # 13. Offer interactive mode
    _offer_interactive(navigator, scanner, scan_results, ledger)


def _offer_interactive(navigator, scanner, scan_results, ledger):
    """Ask if Governor wants to enter interactive mode."""
    if not navigator.available:
        return
    print("  Enter interactive mode? (y/n)")
    try:
        choice = input("  > ").strip().lower()
    except (KeyboardInterrupt, EOFError):
        print()
        return
    if choice == "y":
        interactive_mode(navigator, scanner, scan_results, ledger)


# ===========================================================================
# ARGUMENT PARSING
# ===========================================================================


def parse_args():
    parser = argparse.ArgumentParser(
        description="Direction Agent v2 — Intelligent Project Navigator",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Examples:\n"
            "  python3 direction.py                  Daily check-in\n"
            "  python3 direction.py --chat            Interactive mode\n"
            "  python3 direction.py --scan            Scan codebase\n"
            "  python3 direction.py --state           Show project state\n"
            '  python3 direction.py --park "idea"     Park an idea\n'
            '  python3 direction.py --queue "task"    Queue a task\n'
            '  python3 direction.py --update "msg"    Log an update\n'
            "  python3 direction.py --history         Show recent days\n"
            "  python3 direction.py --reset           Fresh start\n"
        ),
    )
    parser.add_argument(
        "--chat",
        action="store_true",
        help="Skip check-in, go straight to interactive mode",
    )
    parser.add_argument("--scan", action="store_true", help="Run scanner only")
    parser.add_argument("--state", action="store_true", help="Print project_state.md")
    parser.add_argument("--update", type=str, help="Log an update (LLM classifies)")
    parser.add_argument("--park", type=str, help="Park a future idea")
    parser.add_argument(
        "--queue", type=str, help="Queue a task"
    )
    parser.add_argument(
        "--priority",
        type=int,
        default=None,
        help="Priority position for --queue (1 = top)",
    )
    parser.add_argument("--history", action="store_true", help="Show recent activity")
    parser.add_argument("--reset", action="store_true", help="Reset all state")
    return parser.parse_args()


# ===========================================================================
# MAIN
# ===========================================================================


def main():
    args = parse_args()

    # --reset
    if args.reset:
        for f in [STATE_FILE, LEDGER_FILE]:
            if os.path.exists(f):
                os.remove(f)
                print("  Removed: %s" % os.path.basename(f))
        print("  State reset. Run again for a fresh start.")
        return

    # --history
    if args.history:
        state = load_state()
        if state is None:
            print("\n  No state file yet. Run direction.py first.\n")
            return
        show_history(state)
        return

    # Initialize components
    scanner = Scanner()
    ledger = Ledger()
    navigator = Navigator()

    # --scan
    if args.scan:
        scan_results = scanner.scan()
        display_scan(scan_results, scanner)
        if ledger.exists():
            ledger.update_built_from_scan(scan_results)
            issues = scanner.check_discrepancies(scan_results, ledger.load())
            display_discrepancies(issues)
            print("  Ledger Built section updated.\n")
        else:
            print("  No project_state.md yet. Run daily flow to create one.\n")
        return

    # --state
    if args.state:
        content = ledger.load()
        if content:
            print()
            print(content)
        else:
            print("\n  No project_state.md yet. Run daily flow to create one.\n")
        return

    # --park
    if args.park:
        if not ledger.exists():
            scan_results = scanner.scan()
            ledger.create_initial(scan_results)
            print("  Created initial project_state.md")
        _handle_park(args.park, navigator, ledger)
        return

    # --queue
    if args.queue:
        if not ledger.exists():
            scan_results = scanner.scan()
            ledger.create_initial(scan_results)
            print("  Created initial project_state.md")
        _handle_queue(args.queue, args.priority, navigator, ledger)
        return

    # --update
    if args.update:
        if not ledger.exists():
            scan_results = scanner.scan()
            ledger.create_initial(scan_results)
            print("  Created initial project_state.md")
        _handle_update(args.update, navigator, ledger)
        return

    # --chat
    if args.chat:
        scan_results = scanner.scan()
        if not ledger.exists():
            ledger.create_initial(scan_results)
            print("  Created initial project_state.md")
        else:
            ledger.update_built_from_scan(scan_results)
        interactive_mode(navigator, scanner, scan_results, ledger)
        return

    # DEFAULT: Daily flow
    state = load_state()
    if state is None:
        state = default_state()
    else:
        state = migrate_state(state)

    daily_flow(state, scanner, ledger, navigator)


if __name__ == "__main__":
    main()
