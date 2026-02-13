#!/usr/bin/env python3
"""
soren_tools.py — Tool definitions, execution, and registry for Soren.

Tools are the agent's interface with the world. Each tool:
  1. Has an Anthropic API schema definition
  2. Has a Python execution function
  3. Is validated by the security system before execution
  4. Is tracked by the trust system after execution
"""

import json
import os
import subprocess
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Tuple

from soren_config import SorenConfig
from soren_security import SecurityValidator
from soren_trust import TrustSystem
from soren_logging import SorenLogger, Timer


# =============================================================================
# TOOL SCHEMA DEFINITIONS (for Anthropic API)
# =============================================================================

TOOL_SCHEMAS: List[Dict[str, Any]] = [
    {
        "name": "get_current_time",
        "description": (
            "Returns the current date and time in a human-readable format. "
            "Use this when the user asks about the current time, date, or day."
        ),
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": [],
        },
    },
    {
        "name": "read_file",
        "description": (
            "Reads the contents of a local file and returns it as a string. "
            "Use this when the user asks about the contents of a specific file "
            "or wants you to read a file. Files must be within the project directory."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "filepath": {
                    "type": "string",
                    "description": "The path to the file to read (relative to project directory)",
                },
            },
            "required": ["filepath"],
        },
    },
    {
        "name": "write_file",
        "description": (
            "Creates a new file or overwrites an existing file with the specified content. "
            "Use this when the user asks you to create a file or write content to a file. "
            "Files must be within the project directory. Critical system files are protected."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "filepath": {
                    "type": "string",
                    "description": "The path to the file to write (relative to project directory)",
                },
                "content": {
                    "type": "string",
                    "description": "The content to write to the file",
                },
            },
            "required": ["filepath", "content"],
        },
    },
    {
        "name": "list_directory",
        "description": (
            "Lists the contents of a directory, showing filenames, sizes, and types. "
            "Use this when the user wants to see what files are in a directory, "
            "explore the directory structure, sort/organize/review/audit a folder, "
            "or identify files for cleanup. This is the FIRST STEP before reviewing, "
            "organizing, or deleting files in a directory. Directories must be within the project. "
            "Returns file/directory names, sizes in bytes, and entry types (file, directory, symlink)."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "The directory path to list (relative to project directory, or '.' for current)",
                },
            },
            "required": ["path"],
        },
    },
    {
        "name": "delete_file",
        "description": (
            "Deletes a file from the file system. THIS IS PERMANENT AND IRREVERSIBLE. "
            "Use with extreme caution. Only delete files that are clearly identified as "
            "temporary, redundant, or explicitly approved by the user for deletion. "
            "Cannot delete directories (files only). Critical system files are protected. "
            "Requires explicit user confirmation before execution."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "filepath": {
                    "type": "string",
                    "description": "The path to the file to delete (relative to project directory)",
                },
                "reason": {
                    "type": "string",
                    "description": "Brief explanation of why this file should be deleted (for audit trail)",
                },
            },
            "required": ["filepath", "reason"],
        },
    },
    {
        "name": "shell_command",
        "description": (
            "Execute a shell command and return stdout/stderr. "
            "Use this to run code, execute scripts, run tests, install packages, "
            "check system status, or perform any operation that requires shell access. "
            "Commands run in the project directory by default. "
            "Requires explicit user confirmation before execution."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "command": {
                    "type": "string",
                    "description": "The shell command to execute",
                },
                "working_directory": {
                    "type": "string",
                    "description": (
                        "Directory to run the command in "
                        "(relative to project directory, or absolute). "
                        "Defaults to project root."
                    ),
                },
                "timeout": {
                    "type": "integer",
                    "description": "Maximum execution time in seconds (default: 30)",
                },
            },
            "required": ["command"],
        },
    },
]


# =============================================================================
# HITL CONFIRMATION
# =============================================================================

def confirm_operation(
    operation_desc: str,
    trust_system: Optional[TrustSystem] = None,
    tool_name: Optional[str] = None,
    logger: Optional[SorenLogger] = None,
    confirm_callback: Optional[Callable[[str, Dict[str, Any]], bool]] = None,
) -> bool:
    """
    Prompt user for confirmation, respecting trust system auto-approval.

    Args:
        operation_desc: Human-readable description of the operation
        trust_system: Trust system for auto-approval check
        tool_name: Tool name for trust lookup
        logger: Logger for recording the decision

    Returns:
        True if approved (by user or auto-approve), False if denied
    """
    # Check test mode
    if os.environ.get("SOREN_TEST_MODE") == "1":
        return True

    # Irreversible operations require explicit confirmation (never auto-approve)
    force_manual_confirm = tool_name in {"delete_file", "shell_command"}

    # Check trust system for auto-approval
    if not force_manual_confirm and trust_system and tool_name:
        should_auto, reason = trust_system.should_auto_approve(tool_name)
        if should_auto:
            print(f"  [auto-approved] {reason}")
            if logger:
                logger.log("CONFIRMATION", {
                    "operation_type": tool_name,
                    "decision": "AUTO_APPROVED",
                    "reason": reason,
                })
            return True

    # Manual confirmation via callback (task-mode HITL)
    if confirm_callback and tool_name:
        try:
            approved = bool(confirm_callback(tool_name, {"operation_desc": operation_desc}))
        except Exception:
            approved = False
        if logger:
            logger.log("CONFIRMATION", {
                "operation_type": tool_name,
                "decision": "APPROVED" if approved else "DENIED",
                "source": "callback",
            })
        return approved

    # Manual confirmation via terminal prompt
    print("\n" + "=" * 60)
    print("⚠️  CONFIRMATION REQUIRED")
    print("=" * 60)
    print(operation_desc)
    print("=" * 60)
    confirmation = input("Proceed? (y/N): ").strip().lower()
    print("=" * 60 + "\n")

    approved = confirmation == "y"

    if logger:
        logger.log("CONFIRMATION", {
            "operation_type": tool_name or "unknown",
            "decision": "APPROVED" if approved else "DENIED",
        })

    return approved


# =============================================================================
# TOOL EXECUTION FUNCTIONS
# =============================================================================

def execute_get_current_time(**kwargs) -> str:
    """Returns the current date and time."""
    now = datetime.now()
    return now.strftime("%A, %B %d, %Y at %I:%M:%S %p")


def execute_read_file(
    filepath: str,
    security: SecurityValidator,
    **kwargs,
) -> str:
    """Read a file with security validation."""
    is_valid, resolved, error = security.validate_read(filepath)
    if not is_valid:
        return f"Error: {error}"

    try:
        with open(resolved, "r") as f:
            content = f.read()
        return content
    except PermissionError:
        return f"Error: Permission denied reading '{filepath}'"
    except UnicodeDecodeError:
        return f"Error: File contains binary data or invalid encoding: '{filepath}'"
    except Exception as e:
        return f"Error reading file: {e}"


def execute_write_file(
    filepath: str,
    content: str,
    security: SecurityValidator,
    trust_system: Optional[TrustSystem] = None,
    logger: Optional[SorenLogger] = None,
    **kwargs,
) -> str:
    """Write a file with security validation, HITL confirmation, and atomic write."""
    # Security validation
    is_valid, resolved, error = security.validate_write(filepath, content)
    if not is_valid:
        return f"Error: {error}"

    # HITL confirmation
    operation_desc = security.describe_operation("write", filepath, content)
    if not confirm_operation(
        operation_desc,
        trust_system,
        "write_file",
        logger,
        kwargs.get("confirm_callback"),
    ):
        return f"Cancelled: Write to '{filepath}' cancelled by user"

    # Atomic write
    temp_path = resolved + ".tmp"
    try:
        with open(temp_path, "w") as f:
            f.write(content)

        # Verify
        with open(temp_path, "r") as f:
            if f.read() != content:
                raise IOError("Write verification failed: content mismatch")

        os.replace(temp_path, resolved)
        content_bytes = len(content.encode("utf-8"))
        return f"Success: File written to '{filepath}' ({content_bytes:,} bytes)"

    except PermissionError:
        return f"Error: Permission denied writing to '{filepath}'"
    except Exception as e:
        return f"Error writing file: {e}"
    finally:
        if os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except OSError:
                pass


def execute_list_directory(
    path: str,
    security: SecurityValidator,
    **kwargs,
) -> str:
    """
    List directory contents with security validation.

    Returns formatted listing with filenames, sizes, and types.
    Symlinks are validated to prevent information disclosure outside allowed directories.
    """
    # Security validation
    is_valid, resolved, error = security.validate_list_directory(path)
    if not is_valid:
        return f"Error: {error}"

    try:
        entries = []
        with os.scandir(resolved) as scanner:
            for entry in scanner:
                try:
                    # Determine entry type and handle symlinks securely
                    if entry.is_symlink():
                        entry_type = "symlink"
                        # Validate symlink target is within allowed directories
                        try:
                            target = os.path.realpath(entry.path)
                            if not security.is_path_allowed(target):
                                entry_type = "symlink (target outside project)"
                        except OSError:
                            entry_type = "symlink (broken)"
                    elif entry.is_dir():
                        entry_type = "directory"
                    elif entry.is_file():
                        entry_type = "file"
                    else:
                        entry_type = "other"

                    # Get size (don't follow symlinks to avoid accessing external files)
                    try:
                        stat = entry.stat(follow_symlinks=False)
                        size = stat.st_size
                    except OSError:
                        size = 0

                    entries.append({
                        "name": entry.name,
                        "type": entry_type,
                        "size": size,
                    })

                except OSError:
                    # If we can't stat an individual entry, record it as an error
                    entries.append({
                        "name": entry.name,
                        "type": "error (permission denied)",
                        "size": 0,
                    })

        # Sort entries: directories first, then files, then by name
        def sort_key(e):
            type_order = {
                "directory": 0,
                "file": 1,
                "symlink": 2,
                "symlink (target outside project)": 3,
                "symlink (broken)": 4,
                "other": 5,
                "error (permission denied)": 6,
            }
            return (type_order.get(e["type"], 99), e["name"].lower())

        entries.sort(key=sort_key)

        # Format output
        if not entries:
            return f"Directory is empty: {path}"

        lines = [f"Contents of '{path}' ({len(entries)} entries):"]
        lines.append("-" * 80)
        lines.append(f"{'Size (bytes)':>15}  {'Type':<30}  Name")
        lines.append("-" * 80)

        for e in entries:
            size_str = f"{e['size']:,}" if e['size'] > 0 else "-"
            lines.append(f"{size_str:>15}  {e['type']:<30}  {e['name']}")

        lines.append("-" * 80)
        total_size = sum(e['size'] for e in entries)
        lines.append(f"Total size: {total_size:,} bytes")

        return "\n".join(lines)

    except PermissionError:
        return f"Error: Permission denied accessing directory: {path}"
    except Exception as e:
        return f"Error listing directory: {e}"


def execute_delete_file(
    filepath: str,
    reason: str,
    security: SecurityValidator,
    trust_system: Optional[TrustSystem] = None,
    logger: Optional[SorenLogger] = None,
    **kwargs,
) -> str:
    """
    Delete a file with security validation and HITL confirmation.

    THIS IS IRREVERSIBLE. Always requires user confirmation.

    Security features:
      - Validates path is within allowed directories
      - Blocks directory deletion (files only)
      - Protects critical files
      - Deletes symlinks without following them (deletes link, not target)
      - Full audit trail logging

    Args:
        filepath: Path to file to delete
        reason: Explanation for deletion (logged for audit trail)
        security: Security validator
        trust_system: Trust system (for confirmation)
        logger: Logger (for audit trail)

    Returns:
        Success or error message
    """
    # Security validation
    is_valid, resolved, error = security.validate_delete(filepath)
    if not is_valid:
        return f"Error: {error}"

    # Get file info for confirmation prompt
    try:
        if os.path.islink(resolved):
            file_type = "symlink"
            stat = os.lstat(resolved)  # Don't follow symlink
        else:
            file_type = "file"
            stat = os.stat(resolved)

        file_size = stat.st_size
    except OSError as e:
        return f"Error: Cannot access file for deletion: {e}"

    # Build confirmation prompt
    operation_desc = (
        f"Operation: FILE_DELETE (PERMANENT)\n"
        f"File: {filepath}\n"
        f"Resolved: {resolved}\n"
        f"Type: {file_type}\n"
        f"Size: {file_size:,} bytes\n"
        f"Reason: {reason}\n"
        f"\n"
        f"⚠️  WARNING: This deletion is PERMANENT and IRREVERSIBLE.\n"
        f"⚠️  The file cannot be recovered after deletion."
    )

    # HITL confirmation (ALWAYS required for deletion)
    if not confirm_operation(
        operation_desc,
        trust_system,
        "delete_file",
        logger,
        kwargs.get("confirm_callback"),
    ):
        if logger:
            logger.log("FILE_DELETE_CANCELLED", {
                "filepath": filepath,
                "resolved": resolved,
                "reason": reason,
            })
        return f"Cancelled: Deletion of '{filepath}' cancelled by user"

    # Perform deletion
    try:
        # Log before deletion (in case something goes wrong)
        if logger:
            logger.log("FILE_DELETE_ATTEMPT", {
                "filepath": filepath,
                "resolved": resolved,
                "type": file_type,
                "size": file_size,
                "reason": reason,
            })

        # Delete the file (or symlink, without following it)
        os.remove(resolved)

        # Log success
        if logger:
            logger.log("FILE_DELETE_SUCCESS", {
                "filepath": filepath,
                "resolved": resolved,
                "type": file_type,
                "size": file_size,
                "reason": reason,
            })

        return f"Success: Deleted '{filepath}' ({file_size:,} bytes) - {reason}"

    except PermissionError:
        error_msg = f"Error: Permission denied deleting '{filepath}'"
        if logger:
            logger.log("FILE_DELETE_FAILED", {
                "filepath": filepath,
                "resolved": resolved,
                "error": "permission_denied",
            })
        return error_msg

    except OSError as e:
        error_msg = f"Error: Failed to delete '{filepath}': {e}"
        if logger:
            logger.log("FILE_DELETE_FAILED", {
                "filepath": filepath,
                "resolved": resolved,
                "error": str(e),
            })
        return error_msg


MAX_OUTPUT_CHARS = 50_000


def execute_shell_command(
    command: str,
    security: SecurityValidator,
    working_directory: Optional[str] = None,
    timeout: Optional[int] = None,
    trust_system: Optional[TrustSystem] = None,
    logger: Optional[SorenLogger] = None,
    **kwargs,
) -> str:
    """
    Execute a shell command with security validation, HITL confirmation,
    timeout enforcement, and output truncation.

    Security features:
      - Validates command against destructive pattern blocklist
      - Validates working directory is within allowed paths
      - Always requires user confirmation
      - Enforces timeout (default 30s)
      - Truncates output to prevent token explosion

    Args:
        command: Shell command to execute
        security: Security validator
        working_directory: Directory to execute in (default: project root)
        timeout: Max seconds to allow (default: 30)
        trust_system: Trust system (for confirmation)
        logger: Logger (for audit trail)

    Returns:
        JSON string with exit_code, stdout, stderr, timed_out
    """
    if timeout is None:
        timeout = 30

    # Security validation
    is_valid, resolved_dir, error = security.validate_shell_command(
        command, working_directory,
    )
    if not is_valid:
        return f"Error: {error}"

    # HITL confirmation
    operation_desc = (
        f"Operation: SHELL_COMMAND\n"
        f"Command: {command}\n"
        f"Working Directory: {resolved_dir}\n"
        f"Timeout: {timeout}s\n"
        f"\n"
        f"This will execute the command in a system shell."
    )
    if not confirm_operation(
        operation_desc,
        trust_system,
        "shell_command",
        logger,
        kwargs.get("confirm_callback"),
    ):
        return f"Cancelled: Shell command cancelled by user"

    # Log before execution
    if logger:
        logger.log("SHELL_COMMAND_ATTEMPT", {
            "command": command,
            "working_directory": resolved_dir,
            "timeout": timeout,
        })

    # Execute
    try:
        result = subprocess.run(
            command,
            shell=True,
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=resolved_dir,
        )

        stdout = result.stdout
        stderr = result.stderr

        # Truncate if needed
        stdout_truncated = len(stdout) > MAX_OUTPUT_CHARS
        stderr_truncated = len(stderr) > MAX_OUTPUT_CHARS
        if stdout_truncated:
            stdout = stdout[:MAX_OUTPUT_CHARS] + f"\n... [truncated, {len(result.stdout):,} chars total]"
        if stderr_truncated:
            stderr = stderr[:MAX_OUTPUT_CHARS] + f"\n... [truncated, {len(result.stderr):,} chars total]"

        output = json.dumps({
            "exit_code": result.returncode,
            "stdout": stdout,
            "stderr": stderr,
            "timed_out": False,
        })

        if logger:
            logger.log("SHELL_COMMAND_SUCCESS", {
                "command": command,
                "exit_code": result.returncode,
                "stdout_len": len(result.stdout),
                "stderr_len": len(result.stderr),
                "stdout_truncated": stdout_truncated,
                "stderr_truncated": stderr_truncated,
            })

        return output

    except subprocess.TimeoutExpired as e:
        stdout = (e.stdout or "") if isinstance(e.stdout, str) else (e.stdout or b"").decode("utf-8", errors="replace")
        stderr = (e.stderr or "") if isinstance(e.stderr, str) else (e.stderr or b"").decode("utf-8", errors="replace")

        if len(stdout) > MAX_OUTPUT_CHARS:
            stdout = stdout[:MAX_OUTPUT_CHARS] + "\n... [truncated]"
        if len(stderr) > MAX_OUTPUT_CHARS:
            stderr = stderr[:MAX_OUTPUT_CHARS] + "\n... [truncated]"

        output = json.dumps({
            "exit_code": -1,
            "stdout": stdout,
            "stderr": stderr,
            "timed_out": True,
        })

        if logger:
            logger.log("SHELL_COMMAND_TIMEOUT", {
                "command": command,
                "timeout": timeout,
            })

        return output

    except (subprocess.SubprocessError, OSError) as e:
        error_msg = f"Error: Command execution failed: {e}"

        if logger:
            logger.log("SHELL_COMMAND_FAILED", {
                "command": command,
                "error": str(e),
                "error_type": type(e).__name__,
            })

        return error_msg


# =============================================================================
# TOOL EXECUTOR
# =============================================================================

class ToolExecutor:
    """
    Executes tools with security validation, trust tracking, and logging.

    This is the single point of tool execution — all tool calls flow through here.
    """

    def __init__(
        self,
        config: SorenConfig,
        security: SecurityValidator,
        trust_system: TrustSystem,
        logger: SorenLogger,
    ):
        self.config = config
        self.security = security
        self.trust = trust_system
        self.logger = logger

        # Tool registry: name -> (function, requires_confirmation)
        self._registry: Dict[str, Tuple[Callable, bool]] = {
            "get_current_time": (execute_get_current_time, False),
            "read_file": (execute_read_file, False),
            "write_file": (execute_write_file, True),
            "list_directory": (execute_list_directory, False),
            "delete_file": (execute_delete_file, True),  # ALWAYS requires confirmation
            "shell_command": (execute_shell_command, True),  # ALWAYS requires confirmation
        }

    def execute(
        self,
        tool_name: str,
        tool_input: Dict[str, Any],
        iteration: int = 1,
        max_iterations: int = 1,
        confirm_callback: Optional[Callable[[str, Dict[str, Any]], bool]] = None,
    ) -> Tuple[str, bool]:
        """
        Execute a tool call with full validation, logging, and trust tracking.

        Args:
            tool_name: Name of the tool to execute
            tool_input: Input parameters for the tool
            iteration: Current iteration number
            max_iterations: Maximum iterations allowed

        Returns:
            (result_string, is_error)
        """
        # Check tool exists
        if tool_name not in self._registry:
            error_msg = f"Error: Unknown tool '{tool_name}'"
            self.logger.log("TOOL_RESULT", {
                "tool_name": tool_name,
                "result": error_msg,
                "status": "error",
            })
            return error_msg, True

        func, requires_confirmation = self._registry[tool_name]

        # Log the call
        correlation_id = self.logger.log("TOOL_CALL", {
            "tool_name": tool_name,
            "inputs": {k: (v[:200] + "..." if isinstance(v, str) and len(v) > 200 else v)
                       for k, v in tool_input.items()} if tool_input else {},
            "iteration": iteration,
            "max_iterations": max_iterations,
        })

        # Display
        if tool_input:
            params_str = ", ".join(
                f"{k}={repr(v[:50] + '...' if isinstance(v, str) and len(v) > 50 else v)}"
                for k, v in tool_input.items()
            )
            print(f"  [tool call] {tool_name}({params_str}) [iteration {iteration}/{max_iterations}]")
        else:
            print(f"  [tool call] {tool_name}() [iteration {iteration}/{max_iterations}]")

        # Execute with timing
        with Timer() as timer:
            try:
                # Build kwargs based on what the function needs
                kwargs = dict(tool_input) if tool_input else {}
                kwargs["security"] = self.security
                kwargs["trust_system"] = self.trust
                kwargs["logger"] = self.logger
                kwargs["confirm_callback"] = confirm_callback

                result = func(**kwargs)

            except TypeError:
                # Function doesn't accept extra kwargs — call with just tool_input
                try:
                    if tool_input:
                        result = func(**tool_input)
                    else:
                        result = func()
                except Exception as e:
                    result = f"Error executing {tool_name}: {e}"

            except Exception as e:
                result = f"Error executing {tool_name}: {e}"

        # Determine success/failure
        is_error = isinstance(result, str) and (
            result.startswith("Error:") or result.startswith("Cancelled:")
        )
        status = "error" if is_error else "success"

        # Update trust
        confidence = self.trust.get_confidence(tool_name)
        if is_error:
            new_confidence = self.trust.record_failure(tool_name, result)
        else:
            new_confidence = self.trust.record_success(tool_name)

        # Log result
        self.logger.log("TOOL_RESULT", {
            "tool_name": tool_name,
            "result": result[:500] if len(result) > 500 else result,
            "status": status,
        }, correlation_id=correlation_id, duration_ms=timer.duration_ms,
           confidence=new_confidence)

        # Log trust update
        self.logger.log("TRUST_UPDATE", {
            "tool_name": tool_name,
            "outcome": status,
            "old_confidence": round(confidence, 4),
            "new_confidence": round(new_confidence, 4),
        }, correlation_id=correlation_id)

        # Display result
        result_display = result[:200] + "..." if len(result) > 200 else result
        print(f"  [tool result] {result_display}")

        return result, is_error
