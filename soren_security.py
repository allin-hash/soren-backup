#!/usr/bin/env python3
"""
soren_security.py — Pragmatic security for a single-user local AI agent.

Threat model:
  1. LLM hallucinating dangerous file paths or commands
  2. Accidental overwrites of critical project files
  3. Prompt injection leading to unwanted file operations
  4. Runaway writes (huge files filling disk)

NOT defending against:
  - Malicious local attackers (they already have shell access)
  - TOCTOU races (single-threaded agent)
  - Network-based attacks (local tool execution only)
"""

import os
import shutil
from typing import Tuple, Optional, List

from soren_config import SorenConfig


class SecurityError(Exception):
    """Raised when a security check fails."""
    pass


class SecurityValidator:
    """
    Validates file operations against the actual threat model
    for a single-user local AI agent.
    """

    def __init__(self, config: SorenConfig):
        self.config = config
        self.base_dir = os.path.realpath(config.base_dir)
        self.critical_files = set(config.critical_files)
        self.blocked_dirs = [os.path.realpath(d) for d in config.blocked_directories]
        self.max_file_size = config.max_file_size_bytes

    def validate_read(self, filepath: str) -> Tuple[bool, str, Optional[str]]:
        """
        Validate a file path for reading.

        Returns:
            (is_valid, resolved_path, error_message)
        """
        try:
            resolved = self._resolve_path(filepath)
        except SecurityError as e:
            return False, "", str(e)

        # Check blocked directories
        error = self._check_blocked_dirs(resolved)
        if error:
            return False, "", error

        # Enforce read scope to project (plus temp for tests)
        if not self._is_path_in_allowed_roots(resolved):
            return False, "", (
                f"Read blocked: path is outside project directory.\n"
                f"  Requested: {resolved}\n"
                f"  Allowed:   {self.base_dir}/"
            )

        # Check file exists and is readable
        if not os.path.exists(resolved):
            return False, "", f"File not found: {filepath}"
        if not os.path.isfile(resolved):
            return False, "", f"Not a file: {filepath}"

        return True, resolved, None

    def validate_write(self, filepath: str, content: str) -> Tuple[bool, str, Optional[str]]:
        """
        Validate a file path and content for writing.

        Returns:
            (is_valid, resolved_path, error_message)
        """
        try:
            resolved = self._resolve_path(filepath)
        except SecurityError as e:
            return False, "", str(e)

        # Check blocked directories
        error = self._check_blocked_dirs(resolved)
        if error:
            return False, "", error

        # Check path is within allowed directory (allow temp dirs for testing)
        if not self._is_path_in_allowed_roots(resolved):
            return False, "", (
                f"Write blocked: path is outside project directory.\n"
                f"  Requested: {resolved}\n"
                f"  Allowed:   {self.base_dir}/"
            )

        # Check critical files
        basename = os.path.basename(resolved)
        if basename in self.critical_files:
            return False, "", f"Write blocked: '{basename}' is a protected file. Cannot overwrite."

        # Check parent directory exists
        parent = os.path.dirname(resolved)
        if parent and not os.path.isdir(parent):
            return False, "", f"Parent directory does not exist: {parent}"

        # Validate content
        error = self._validate_content(content)
        if error:
            return False, "", error

        # Check disk space
        error = self._check_disk_space(resolved, content)
        if error:
            return False, "", error

        return True, resolved, None

    def validate_list_directory(self, path: str) -> Tuple[bool, str, Optional[str]]:
        """
        Validate a directory path for listing.

        Returns:
            (is_valid, resolved_path, error_message)
        """
        try:
            resolved = self._resolve_path(path)
        except SecurityError as e:
            return False, "", str(e)

        # Check blocked directories
        error = self._check_blocked_dirs(resolved)
        if error:
            return False, "", error

        # Enforce list scope to project (plus temp for tests)
        if not self._is_path_in_allowed_roots(resolved):
            return False, "", (
                f"List blocked: path is outside project directory.\n"
                f"  Requested: {resolved}\n"
                f"  Allowed:   {self.base_dir}/"
            )

        # Check directory exists and is a directory
        if not os.path.exists(resolved):
            return False, "", f"Directory not found: {path}"
        if not os.path.isdir(resolved):
            return False, "", f"Not a directory: {path}"

        return True, resolved, None

    def is_path_allowed(self, path: str) -> bool:
        """
        Check if a resolved path is within allowed directories.
        Used for validating symlink targets.

        Args:
            path: Already-resolved absolute path

        Returns:
            True if path is allowed, False otherwise
        """
        # Check if in blocked directory
        if self._check_blocked_dirs(path):
            return False

        # Check if in base directory or temp directory
        import tempfile
        temp_dir = os.path.realpath(tempfile.gettempdir())
        is_in_temp = path.startswith(temp_dir + os.sep) or path == temp_dir
        is_in_base = path.startswith(self.base_dir + os.sep) or path == self.base_dir

        return is_in_base or is_in_temp

    def validate_delete(self, filepath: str) -> Tuple[bool, str, Optional[str]]:
        """
        Validate a file path for deletion.

        Security constraints:
          - Path must be within allowed directories
          - Cannot delete directories (files only)
          - Cannot delete critical protected files
          - Symlinks: deletes the link itself, NOT the target

        Returns:
            (is_valid, resolved_path, error_message)
        """
        try:
            # For deletion, we need special handling:
            # - Resolve parent directory (to handle /var vs /private/var)
            # - But DON'T follow final symlink (we want to delete the link)
            expanded = os.path.expanduser(filepath)

            # Get absolute path
            if os.path.isabs(expanded):
                abs_path = expanded
            else:
                abs_path = os.path.join(self.base_dir, expanded)

            # Resolve parent directory symlinks, but not the file itself
            parent = os.path.dirname(abs_path)
            filename = os.path.basename(abs_path)

            # Resolve parent to handle /var -> /private/var
            resolved_parent = os.path.realpath(parent)
            resolved = os.path.join(resolved_parent, filename)

        except Exception as e:
            return False, "", f"Path resolution failed: {e}"

        # Check blocked directories
        error = self._check_blocked_dirs(resolved_parent)
        if error:
            return False, "", error

        # Check path is within allowed directory
        if not self._is_path_in_allowed_roots(resolved):
            return False, "", (
                f"Delete blocked: path is outside project directory.\n"
                f"  Requested: {resolved}\n"
                f"  Allowed:   {self.base_dir}/"
            )

        # Check file exists
        if not os.path.exists(resolved) and not os.path.islink(resolved):
            return False, "", f"File not found: {filepath}"

        # Block directory deletion (too risky - require separate tool)
        if os.path.isdir(resolved) and not os.path.islink(resolved):
            return False, "", (
                f"Delete blocked: '{filepath}' is a directory.\n"
                f"Directory deletion not supported for safety. Delete contents first."
            )

        # Check critical files
        basename = os.path.basename(resolved)
        if basename in self.critical_files:
            return False, "", (
                f"Delete blocked: '{basename}' is a protected critical file.\n"
                f"Cannot delete core system files."
            )

        return True, resolved, None

    def validate_shell_command(
        self, command: str, working_directory: Optional[str] = None,
    ) -> Tuple[bool, str, Optional[str]]:
        """
        Validate a shell command before execution.

        Checks for:
          - Empty commands
          - Known destructive command patterns (rm -rf /, mkfs, dd, fork bombs, etc.)
          - Working directory within allowed paths

        Returns:
            (is_valid, resolved_working_directory, error_message)
        """
        if not command or not command.strip():
            return False, "", "Empty command"

        # Blocked patterns: (normalized_pattern, description)
        # Normalization: lowercase, spaces removed — catches trivial spacing evasion
        # but NOT sophisticated encoding. That's fine per threat model (LLM hallucination).
        BLOCKED_PATTERNS = [
            # Destructive filesystem operations
            ("rm-rf/", "Recursive delete from root"),
            ("rm-rf/*", "Recursive delete of root contents"),
            ("rm-rf~", "Recursive delete of home directory"),
            ("mkfs.", "Filesystem format"),
            ("mkfs ", "Filesystem format"),
            ("ddif=/dev/", "Raw disk read/write"),
            ("ddof=/dev/", "Raw disk write"),
            (">/dev/sda", "Direct disk overwrite"),
            (">/dev/nvme", "Direct disk overwrite"),
            # Fork bomb
            (":(){ :|:& };:", "Fork bomb"),
            (".LoverLace.", "Fork bomb variant"),
            # System control
            ("shutdown-h", "System shutdown"),
            ("shutdown-r", "System reboot"),
            ("poweroff", "System power off"),
            ("init0", "System halt"),
            ("init6", "System reboot"),
            # Permission destruction on root
            ("chmod-r777/", "Recursive permission change on root"),
            ("chown-r", "Recursive ownership change"),
        ]

        # Normalize command for pattern matching
        cmd_normalized = command.lower().replace(" ", "")

        for pattern, reason in BLOCKED_PATTERNS:
            if pattern.lower().replace(" ", "") in cmd_normalized:
                return False, "", (
                    f"Blocked: {reason} (pattern: '{pattern.strip()}')"
                )

        # Check for pipe-to-shell (remote code execution)
        # Match: curl ... | sh, wget ... | bash, etc.
        cmd_lower = command.lower()
        import re
        if re.search(r'(curl|wget)\s+.*\|\s*(sh|bash|zsh|python)', cmd_lower):
            return False, "", "Blocked: Remote code execution via pipe to shell"

        # Validate working directory
        if working_directory:
            try:
                resolved_dir = self._resolve_path(working_directory)
            except SecurityError as e:
                return False, "", str(e)

            error = self._check_blocked_dirs(resolved_dir)
            if error:
                return False, "", error

            if not os.path.isdir(resolved_dir):
                return False, "", f"Working directory not found: {working_directory}"

            return True, resolved_dir, None

        # Default to project base directory
        return True, self.base_dir, None

    def _resolve_path(self, filepath: str) -> str:
        """Resolve a filepath to absolute, expanding ~ and resolving symlinks."""
        if not filepath or not filepath.strip():
            raise SecurityError("Empty file path")

        expanded = os.path.expanduser(filepath)
        if not os.path.isabs(expanded):
            expanded = os.path.join(self.base_dir, expanded)
        resolved = os.path.realpath(expanded)
        return resolved

    def _is_path_in_allowed_roots(self, resolved_path: str) -> bool:
        """Check if path is within base_dir or temp dir."""
        import tempfile
        temp_dir = os.path.realpath(tempfile.gettempdir())

        is_in_temp = (
            resolved_path.startswith(temp_dir + os.sep)
            or resolved_path == temp_dir
        )
        is_in_base = (
            resolved_path.startswith(self.base_dir + os.sep)
            or resolved_path == self.base_dir
        )
        return is_in_base or is_in_temp

    def _check_blocked_dirs(self, resolved_path: str) -> Optional[str]:
        """Check if path falls within a blocked system directory."""
        # Allow temporary directories (pytest uses these)
        import tempfile
        temp_dir = os.path.realpath(tempfile.gettempdir())
        if resolved_path.startswith(temp_dir + os.sep) or resolved_path == temp_dir:
            return None

        for blocked in self.blocked_dirs:
            if resolved_path.startswith(blocked + os.sep) or resolved_path == blocked:
                return f"Access blocked: system directory {blocked}"
        return None

    def _validate_content(self, content: str) -> Optional[str]:
        """Validate file content before writing."""
        content_bytes = len(content.encode("utf-8"))

        if content_bytes > self.max_file_size:
            return (
                f"Content too large: {content_bytes:,} bytes "
                f"(max: {self.max_file_size:,} bytes)"
            )

        if "\x00" in content:
            return "Content contains null bytes — binary data not supported"

        return None

    def _check_disk_space(self, filepath: str, content: str) -> Optional[str]:
        """Check available disk space before writing."""
        try:
            content_bytes = len(content.encode("utf-8"))
            directory = os.path.dirname(filepath) or "."
            stat = shutil.disk_usage(directory)

            # Require at least 2x content size free
            required = content_bytes * 2
            if stat.free < required:
                return (
                    f"Insufficient disk space: need {required:,} bytes, "
                    f"have {stat.free:,} bytes free"
                )
        except OSError:
            pass  # If we can't check, proceed — the write will fail naturally

        return None

    def describe_operation(self, operation: str, filepath: str,
                           content: Optional[str] = None) -> str:
        """
        Generate a human-readable description of a file operation
        for HITL confirmation prompts.
        """
        resolved = os.path.realpath(os.path.expanduser(filepath))
        exists = os.path.exists(resolved)

        if operation == "write":
            action = "OVERWRITE existing file" if exists else "CREATE new file"
            size = len(content.encode("utf-8")) if content else 0
            preview = content[:200] + "..." if content and len(content) > 200 else (content or "")
            return (
                f"Operation: FILE_WRITE\n"
                f"File: {filepath}\n"
                f"Resolved: {resolved}\n"
                f"Action: {action}\n"
                f"Size: {size:,} bytes\n"
                f"Preview:\n{preview}"
            )
        elif operation == "read":
            return (
                f"Operation: FILE_READ\n"
                f"File: {filepath}\n"
                f"Resolved: {resolved}\n"
                f"Exists: {exists}"
            )
        elif operation == "shell_command":
            return (
                f"Operation: SHELL_COMMAND\n"
                f"Command: {filepath}\n"  # filepath repurposed as command
                f"Working Directory: {content or self.base_dir}"
            )
        return f"Operation: {operation} on {filepath}"
