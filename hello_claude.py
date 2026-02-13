#!/usr/bin/env python3
"""Soren -- conversational AI with identity and purpose."""

import os
import sys
import json
import time
import re
import shutil
from datetime import datetime
from typing import Dict, List, Any, Tuple, Optional, Callable
from pathlib import Path
from dotenv import load_dotenv
import anthropic
import httpx

# Optional: Pydantic for runtime validation (graceful degradation if not installed)
try:
    from pydantic import BaseModel, Field, validator
    PYDANTIC_AVAILABLE = True
except ImportError:
    PYDANTIC_AVAILABLE = False
    # Fallback BaseModel for type hints
    class BaseModel:
        pass

# Load API key from .env
load_dotenv()

# =============================================================================
# TYPE DEFINITIONS AND DATA MODELS
# =============================================================================

if PYDANTIC_AVAILABLE:
    class ConversationMetadata(BaseModel):
        """Metadata for a conversation session with validation."""
        session_start: str = Field(..., description="ISO format timestamp of session start")
        duration: str = Field(..., description="Human-readable session duration")
        total_inputs: int = Field(ge=0, description="Number of user inputs")
        total_tool_calls: int = Field(ge=0, description="Number of tool calls executed")
        total_input_tokens: int = Field(ge=0, description="Total input tokens used")
        total_output_tokens: int = Field(ge=0, description="Total output tokens used")
        total_tokens: int = Field(ge=0, description="Total tokens used")

        @validator('total_tokens')
        def validate_total_tokens(cls, v, values):
            """Ensure total tokens matches sum of input and output."""
            if 'total_input_tokens' in values and 'total_output_tokens' in values:
                expected = values['total_input_tokens'] + values['total_output_tokens']
                if v != expected:
                    raise ValueError(f"Total tokens {v} doesn't match sum {expected}")
            return v

    class ToolCallLog(BaseModel):
        """Log entry for a tool call."""
        tool_name: str
        inputs: Dict[str, Any] = Field(default_factory=dict)
        iteration: int = Field(ge=1)
        max_iterations: int = Field(ge=1)

    class ToolResultLog(BaseModel):
        """Log entry for a tool result."""
        tool_name: str
        result: str
        status: str = Field(default="success", pattern="^(success|error)$")

else:
    # Fallback type aliases when Pydantic is not available
    ConversationMetadata = Dict[str, Any]
    ToolCallLog = Dict[str, Any]
    ToolResultLog = Dict[str, Any]

# Check for API key before doing anything else
if not os.environ.get("ANTHROPIC_API_KEY"):
    print("Error: No API key found.")
    print("Set ANTHROPIC_API_KEY in your .env file or environment.")
    sys.exit(1)

# Load Soren's system prompt from file
# Look in the same directory as this script
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROMPT_PATH = os.path.join(SCRIPT_DIR, "soren_system_prompt_v01.txt")
try:
    with open(PROMPT_PATH, "r") as f:
        SYSTEM_PROMPT = f.read().strip()
except FileNotFoundError:
    print(f"Error: System prompt not found at {PROMPT_PATH}")
    sys.exit(1)

# Define available tools
TOOLS = [
    {
        "name": "get_current_time",
        "description": "Returns the current date and time in a human-readable format. Use this when the user asks about the current time, date, or day.",
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": []
        }
    },
    {
        "name": "read_file",
        "description": "Reads the contents of a local file and returns it as a string. Use this when the user asks about the contents of a specific file or wants you to read a file.",
        "input_schema": {
            "type": "object",
            "properties": {
                "filepath": {
                    "type": "string",
                    "description": "The path to the file to read (can be absolute or relative)"
                }
            },
            "required": ["filepath"]
        }
    },
    {
        "name": "write_file",
        "description": "Creates a new file or overwrites an existing file with the specified content. Use this when the user asks you to create a file or write content to a file.",
        "input_schema": {
            "type": "object",
            "properties": {
                "filepath": {
                    "type": "string",
                    "description": "The path to the file to write (can be absolute or relative)"
                },
                "content": {
                    "type": "string",
                    "description": "The content to write to the file"
                }
            },
            "required": ["filepath", "content"]
        }
    }
]

# =============================================================================
# SECURITY VALIDATION SYSTEM
# =============================================================================

class SecurityValidator:
    """
    Security validation for file operations and user inputs.
    Prevents path traversal, command injection, and other vulnerabilities.
    """

    # Dangerous patterns that should never appear in file operations
    DANGEROUS_PATTERNS = [
        r'\.\./\.\.',           # Path traversal
        r'\.\./',               # Relative path traversal
        r'~/',                  # Home directory (unless explicitly expanded)
        r'/etc/',               # System directories
        r'/var/',               # System directories
        r'/usr/',               # System directories
        r'/bin/',               # Binary directories
        r'/sbin/',              # System binary directories
        r'rm\s+-rf',            # Dangerous shell commands
        r'eval\s*\(',           # Code evaluation
        r'exec\s*\(',           # Code execution
        r'__import__',          # Dynamic imports
        r'subprocess',          # Shell execution
        r'os\.system',          # Command execution
    ]

    @staticmethod
    def get_allowed_base_path():
        """Get the base path where file operations are allowed."""
        # Allow operations within the soren directory
        return os.path.realpath(os.path.join(os.path.dirname(__file__)))

    @staticmethod
    def validate_file_path(filepath: str, operation: str = "read") -> tuple:
        """
        Validate that a file path is safe to use.

        Args:
            filepath: The file path to validate
            operation: Type of operation ("read" or "write")

        Returns:
            tuple: (is_valid: bool, expanded_path: str, error_message: str or None)
        """
        # Expand user home directory
        try:
            expanded_path = os.path.expanduser(filepath)
        except Exception as e:
            return False, None, f"Invalid path format: {str(e)}"

        # Check for dangerous patterns in original filepath
        for pattern in SecurityValidator.DANGEROUS_PATTERNS:
            if re.search(pattern, filepath, re.IGNORECASE):
                return False, None, f"Security: Dangerous pattern detected in path"

        # Get real absolute path (resolves symlinks)
        try:
            # For write operations, parent directory must exist
            if operation == "write":
                parent_dir = os.path.dirname(expanded_path)
                if parent_dir and not os.path.exists(parent_dir):
                    return False, None, f"Parent directory does not exist: {parent_dir}"

            # If file exists, get real path
            if os.path.exists(expanded_path):
                real_path = os.path.realpath(expanded_path)
            else:
                # For new files, resolve parent directory
                parent = os.path.dirname(expanded_path)
                if parent:
                    real_parent = os.path.realpath(parent)
                    real_path = os.path.join(real_parent, os.path.basename(expanded_path))
                else:
                    real_path = os.path.realpath(expanded_path)

        except Exception as e:
            return False, None, f"Cannot resolve path: {str(e)}"

        # Verify path is within allowed base directory
        allowed_base = SecurityValidator.get_allowed_base_path()
        if not real_path.startswith(allowed_base):
            return False, None, f"Security: Path outside allowed directory (allowed: {allowed_base})"

        # Additional checks for write operations
        if operation == "write":
            # Check if path would overwrite a critical file
            critical_files = ["hello_claude.py", "soren", ".env"]
            basename = os.path.basename(real_path)
            if basename in critical_files:
                return False, None, f"Security: Cannot overwrite critical file: {basename}"

        return True, expanded_path, None

    @staticmethod
    def check_disk_space(filepath: str, required_bytes: int) -> tuple:
        """
        Check if there's enough disk space for a write operation.

        Args:
            filepath: Path where file will be written
            required_bytes: Number of bytes needed

        Returns:
            tuple: (has_space: bool, available_bytes: int, error_message: str or None)
        """
        try:
            # Get directory (use parent if file doesn't exist)
            if os.path.isfile(filepath):
                directory = os.path.dirname(filepath)
            else:
                directory = os.path.dirname(filepath) or '.'

            # Get disk usage stats
            stat = shutil.disk_usage(directory)
            available = stat.free

            # Require 2x the needed space as safety margin
            required_with_margin = required_bytes * 2

            if available < required_with_margin:
                return False, available, f"Insufficient disk space: need {required_with_margin:,} bytes, have {available:,} bytes"

            return True, available, None

        except Exception as e:
            return False, 0, f"Cannot check disk space: {str(e)}"

    @staticmethod
    def sanitize_content(content: str, max_size: int = 10_000_000) -> tuple:
        """
        Sanitize and validate file content before writing.

        Args:
            content: The content to validate
            max_size: Maximum allowed content size in bytes (default 10MB)

        Returns:
            tuple: (is_valid: bool, error_message: str or None)
        """
        # Check content size
        content_bytes = len(content.encode('utf-8'))
        if content_bytes > max_size:
            return False, f"Content too large: {content_bytes:,} bytes (max: {max_size:,} bytes)"

        # Check for null bytes (can cause issues)
        if '\x00' in content:
            return False, "Content contains null bytes (binary data not allowed)"

        return True, None

# Tool execution functions
def get_current_time() -> str:
    """Returns the current date and time."""
    now = datetime.now()
    return now.strftime("%A, %B %d, %Y at %I:%M:%S %p")

def read_file(filepath: str) -> str:
    """Reads and returns the contents of a file with security validation."""
    try:
        # Security validation
        is_valid, expanded_path, error_msg = SecurityValidator.validate_file_path(filepath, "read")
        if not is_valid:
            return f"Error: {error_msg}"

        # Read the file
        with open(expanded_path, "r") as f:
            content = f.read()

        return content

    except FileNotFoundError:
        return f"Error: File not found at '{filepath}'"
    except PermissionError:
        return f"Error: Permission denied when reading '{filepath}'"
    except IsADirectoryError:
        return f"Error: '{filepath}' is a directory, not a file"
    except UnicodeDecodeError:
        return f"Error: File contains binary data or invalid encoding: '{filepath}'"
    except Exception as e:
        return f"Error reading file: {str(e)}"

def confirm_dangerous_operation(
    operation_type: str,
    details: Dict[str, Any],
    log_path: Optional[str] = None
) -> bool:
    """
    Prompt the user for confirmation before executing a dangerous operation.

    Args:
        operation_type: Type of operation (e.g., "FILE_WRITE", "FILE_DELETE")
        details: Dictionary with operation details (e.g., filepath, content preview)
        log_path: Optional path to execution log file

    Returns:
        True if user confirms with 'y', False otherwise
    """
    # Skip confirmation in test mode
    if os.environ.get("SOREN_TEST_MODE") == "1":
        return True

    print("\n" + "=" * 60)
    print("⚠️  CONFIRMATION REQUIRED")
    print("=" * 60)
    print(f"Operation: {operation_type}")

    if operation_type == "FILE_WRITE":
        filepath = details.get("filepath", "unknown")
        content = details.get("content", "")
        content_preview = content[:200] + "..." if len(content) > 200 else content
        file_exists = os.path.exists(os.path.expanduser(filepath))

        print(f"File: {filepath}")
        print(f"Action: {'OVERWRITE existing file' if file_exists else 'CREATE new file'}")
        print(f"Content preview:\n{content_preview}")
        print(f"Content length: {len(content)} characters")

    print("=" * 60)
    confirmation = input("Proceed with this operation? (y/N): ").strip().lower()
    print("=" * 60 + "\n")

    approved = confirmation == 'y'

    # Log the confirmation decision
    if log_path:
        log_entry(log_path, "CONFIRMATION", {
            "operation_type": operation_type,
            "decision": "APPROVED" if approved else "DENIED",
            "details": f"{details.get('filepath', 'unknown')}"
        })

    return approved

def write_file(filepath: str, content: str) -> str:
    """
    Creates or overwrites a file with the given content using atomic write operations.
    Includes security validation, disk space checks, and write verification.
    """
    temp_path = None
    try:
        # Security validation for path
        is_valid, expanded_path, error_msg = SecurityValidator.validate_file_path(filepath, "write")
        if not is_valid:
            return f"Error: {error_msg}"

        # Sanitize and validate content
        is_valid, error_msg = SecurityValidator.sanitize_content(content)
        if not is_valid:
            return f"Error: {error_msg}"

        # Check disk space
        content_bytes = len(content.encode('utf-8'))
        has_space, available, error_msg = SecurityValidator.check_disk_space(expanded_path, content_bytes)
        if not has_space:
            return f"Error: {error_msg}"

        # Ask for confirmation before writing
        if not confirm_dangerous_operation("FILE_WRITE", {
            "filepath": filepath,
            "content": content,
            "size_bytes": content_bytes,
            "available_space": available
        }, log_path=execution_log_path):
            return f"Cancelled: File write operation cancelled by user for '{filepath}'"

        # Atomic write: write to temporary file first
        temp_path = expanded_path + ".tmp"

        # Write to temporary file
        with open(temp_path, "w") as f:
            f.write(content)

        # Verify the write by reading back
        with open(temp_path, "r") as f:
            written_content = f.read()

        if written_content != content:
            raise IOError("Write verification failed: content mismatch")

        # Atomic rename (replaces existing file atomically on POSIX systems)
        os.replace(temp_path, expanded_path)
        temp_path = None  # Successfully moved

        return f"Success: File written to '{filepath}' ({content_bytes:,} bytes)"

    except PermissionError:
        return f"Error: Permission denied when writing to '{filepath}'"
    except IsADirectoryError:
        return f"Error: '{filepath}' is a directory, not a file"
    except IOError as e:
        return f"Error: Write operation failed: {str(e)}"
    except Exception as e:
        return f"Error writing file: {str(e)}"
    finally:
        # Clean up temporary file if it still exists
        if temp_path and os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except:
                pass  # Best effort cleanup

# =============================================================================
# RETRY LOGIC FOR TRANSIENT FAILURES
# =============================================================================

def is_transient_error(exception: Exception) -> bool:
    """Determine if an error is likely transient and worth retrying."""
    transient_errors = (
        httpx.ConnectError,
        httpx.TimeoutException,
        httpx.ReadTimeout,
        httpx.WriteTimeout,
        httpx.PoolTimeout,
        anthropic.RateLimitError,
        anthropic.InternalServerError,
        anthropic.APIConnectionError,
    )
    return isinstance(exception, transient_errors)

def retry_with_backoff(
    func: Callable,
    max_retries: int = 3,
    initial_delay: float = 1.0
) -> Any:
    """
    Execute a function with exponential backoff retry logic.

    Args:
        func: Callable to execute
        max_retries: Maximum number of retry attempts
        initial_delay: Initial delay in seconds (doubles with each retry)

    Returns:
        Result of the function call

    Raises:
        The last exception if all retries fail
    """
    delay = initial_delay
    last_exception = None

    for attempt in range(max_retries + 1):  # +1 because first attempt isn't a retry
        try:
            return func()
        except Exception as e:
            last_exception = e

            # Don't retry if it's not a transient error
            if not is_transient_error(e):
                raise

            # Don't retry if we've exhausted attempts
            if attempt >= max_retries:
                raise

            # Determine user-friendly error message
            if isinstance(e, anthropic.RateLimitError):
                error_type = "Rate limit"
                retry_msg = f"Waiting {delay:.1f}s before retry..."
            elif isinstance(e, (httpx.ConnectError, anthropic.APIConnectionError)):
                error_type = "Connection error"
                retry_msg = f"Retrying in {delay:.1f}s..."
            elif isinstance(e, (httpx.TimeoutException, httpx.ReadTimeout, httpx.WriteTimeout, httpx.PoolTimeout)):
                error_type = "Timeout"
                retry_msg = f"Retrying in {delay:.1f}s..."
            elif isinstance(e, anthropic.InternalServerError):
                error_type = "Server error"
                retry_msg = f"Retrying in {delay:.1f}s..."
            else:
                error_type = "Error"
                retry_msg = f"Retrying in {delay:.1f}s..."

            print(f"  [{error_type}] Attempt {attempt + 1}/{max_retries + 1} failed. {retry_msg}")
            time.sleep(delay)
            delay *= 2  # Exponential backoff

    # This should never be reached, but just in case
    raise last_exception

# Map tool names to functions
TOOL_FUNCTIONS = {
    "get_current_time": get_current_time,
    "read_file": read_file,
    "write_file": write_file
}

# =============================================================================
# CONVERSATION SAVING SYSTEM
# =============================================================================

def create_conversation_dir() -> str:
    """Create conversations directory if it doesn't exist."""
    conv_dir = "conversations"
    if not os.path.exists(conv_dir):
        os.makedirs(conv_dir)
    return conv_dir

def save_conversation(
    conversation: List[Dict[str, Any]],
    session_metadata: Dict[str, Any]
) -> str:
    """
    Save the full conversation history to a JSON file with timestamp.

    Args:
        conversation: List of message dictionaries (role, content)
        session_metadata: Dictionary with session info (tokens, duration, etc.)

    Returns:
        Path to the saved conversation file
    """
    # Create conversations directory
    conv_dir = create_conversation_dir()

    # Generate timestamped filename
    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    filename = f"conversation_{timestamp}.json"
    filepath = os.path.join(conv_dir, filename)

    # Build the complete conversation data
    conversation_data = {
        "metadata": {
            "timestamp": datetime.now().isoformat(),
            "session_start": session_metadata.get("session_start"),
            "session_end": datetime.now().isoformat(),
            "duration": session_metadata.get("duration"),
            "total_user_inputs": session_metadata.get("total_inputs", 0),
            "total_tool_calls": session_metadata.get("total_tool_calls", 0),
            "total_input_tokens": session_metadata.get("total_input_tokens", 0),
            "total_output_tokens": session_metadata.get("total_output_tokens", 0),
            "total_tokens": session_metadata.get("total_tokens", 0),
            "model": "claude-sonnet-4-5-20250929"
        },
        "conversation": conversation
    }

    # Save to JSON file
    with open(filepath, "w") as f:
        json.dump(conversation_data, f, indent=2, default=str)

    return filepath

# =============================================================================
# EXECUTION LOGGING SYSTEM
# =============================================================================

def create_log_file() -> str:
    """Create a new execution log file with timestamp-based name."""
    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    log_filename = f"soren_execution_log_{timestamp}.log"

    # Create logs directory if it doesn't exist
    log_dir = "logs"
    if not os.path.exists(log_dir):
        os.makedirs(log_dir)

    log_path = os.path.join(log_dir, log_filename)

    # Write header
    with open(log_path, "w") as f:
        f.write("=" * 80 + "\n")
        f.write("SOREN EXECUTION LOG\n")
        f.write("=" * 80 + "\n")
        f.write(f"Session started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write("=" * 80 + "\n\n")

    return log_path

def log_entry(log_path: str, entry_type: str, data: Dict[str, Any]) -> None:
    """
    Append a log entry to the execution log file.

    Args:
        log_path: Path to the log file
        entry_type: Type of entry (TOOL_CALL, TOOL_RESULT, API_CALL, SESSION_END, etc.)
        data: Dictionary containing the data to log
    """
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]  # millisecond precision

    with open(log_path, "a") as f:
        f.write(f"[{timestamp}] {entry_type}\n")

        if entry_type == "TOOL_CALL":
            f.write(f"  Tool: {data['tool_name']}\n")
            f.write(f"  Iteration: {data['iteration']}/{data['max_iterations']}\n")
            if data.get('inputs'):
                f.write(f"  Inputs:\n")
                for key, value in data['inputs'].items():
                    # Truncate long values for readability
                    value_str = str(value)
                    if len(value_str) > 200:
                        value_str = value_str[:200] + "... [truncated]"
                    f.write(f"    {key}: {value_str}\n")
            else:
                f.write(f"  Inputs: (none)\n")

        elif entry_type == "TOOL_RESULT":
            f.write(f"  Tool: {data['tool_name']}\n")
            result_str = str(data['result'])
            if len(result_str) > 500:
                result_str = result_str[:500] + "... [truncated]"
            f.write(f"  Result: {result_str}\n")
            f.write(f"  Status: {data.get('status', 'success')}\n")

        elif entry_type == "API_CALL":
            f.write(f"  Iteration: {data['iteration']}/{data['max_iterations']}\n")
            f.write(f"  Model: {data['model']}\n")
            f.write(f"  Stop Reason: {data['stop_reason']}\n")

        elif entry_type == "TOKEN_USAGE":
            f.write(f"  Input tokens: {data['input_tokens']}\n")
            f.write(f"  Output tokens: {data['output_tokens']}\n")
            f.write(f"  Total this turn: {data['total_turn']}\n")
            f.write(f"  Session total: {data['session_total']}\n")

        elif entry_type == "USER_INPUT":
            user_text = data['text']
            if len(user_text) > 300:
                user_text = user_text[:300] + "... [truncated]"
            f.write(f"  Input: {user_text}\n")

        elif entry_type == "ASSISTANT_RESPONSE":
            response_text = data['text']
            if len(response_text) > 300:
                response_text = response_text[:300] + "... [truncated]"
            f.write(f"  Response: {response_text}\n")
            f.write(f"  Final iteration: {data.get('iteration', 'N/A')}\n")

        elif entry_type == "SESSION_END":
            f.write(f"  Total user inputs: {data.get('total_inputs', 0)}\n")
            f.write(f"  Total tool calls: {data.get('total_tool_calls', 0)}\n")
            f.write(f"  Total tokens used: {data.get('total_tokens', 0)}\n")
            f.write(f"  Session duration: {data.get('duration', 'N/A')}\n")

        elif entry_type == "ERROR":
            f.write(f"  Error type: {data.get('error_type', 'Unknown')}\n")
            f.write(f"  Message: {data.get('message', 'No message')}\n")

        elif entry_type == "CONFIRMATION":
            f.write(f"  Operation: {data.get('operation_type', 'Unknown')}\n")
            f.write(f"  Decision: {data.get('decision', 'Unknown')}\n")
            f.write(f"  Details: {data.get('details', 'N/A')}\n")

        f.write("\n")

# Global variable for execution log path (can be set by tests)
execution_log_path = None

def main():
    """Main entry point for Soren agent."""
    global execution_log_path

    client = anthropic.Anthropic()
    conversation = []
    total_input_tokens = 0
    total_output_tokens = 0

    # Initialize execution log
    execution_log_path = create_log_file()
    session_start_time = datetime.now()
    total_tool_calls = 0
    total_user_inputs = 0

    print(f"Execution log: {execution_log_path}")
    print("Soren is ready. Type 'quit' to exit.\n")

    while True:
        user_input = input("You: ")

        if user_input.strip().lower() == "quit":
            # Calculate session duration
            session_duration = datetime.now() - session_start_time
            session_duration_str = str(session_duration).split('.')[0]  # Remove microseconds

            # Log session end
            log_entry(execution_log_path, "SESSION_END", {
                "total_inputs": total_user_inputs,
                "total_tool_calls": total_tool_calls,
                "total_tokens": total_input_tokens + total_output_tokens,
                "duration": session_duration_str
            })

            # Save conversation history
            conversation_file = save_conversation(conversation, {
                "session_start": session_start_time.isoformat(),
                "duration": session_duration_str,
                "total_inputs": total_user_inputs,
                "total_tool_calls": total_tool_calls,
                "total_input_tokens": total_input_tokens,
                "total_output_tokens": total_output_tokens,
                "total_tokens": total_input_tokens + total_output_tokens
            })

            print(f"\n📝 Conversation saved to: {conversation_file}")
            print("Goodbye!")
            break

        total_user_inputs += 1

        # Log user input
        log_entry(execution_log_path, "USER_INPUT", {"text": user_input})

        conversation.append({"role": "user", "content": user_input})

        try:
            # Autonomous tool loop with max iterations limit
            MAX_ITERATIONS = 10
            iteration = 0

            while iteration < MAX_ITERATIONS:
                iteration += 1

                # API call with retry logic for transient failures
                def make_api_call():
                    return client.messages.create(
                        model="claude-sonnet-4-5-20250929",
                        max_tokens=1024,
                        system=SYSTEM_PROMPT,
                        tools=TOOLS,
                        messages=conversation,
                    )

                message = retry_with_backoff(make_api_call, max_retries=3, initial_delay=1.0)

                turn_in = message.usage.input_tokens
                turn_out = message.usage.output_tokens
                total_input_tokens += turn_in
                total_output_tokens += turn_out

                # Log API call
                log_entry(execution_log_path, "API_CALL", {
                    "iteration": iteration,
                    "max_iterations": MAX_ITERATIONS,
                    "model": "claude-sonnet-4-5-20250929",
                    "stop_reason": message.stop_reason
                })

                # Log token usage
                log_entry(execution_log_path, "TOKEN_USAGE", {
                    "input_tokens": turn_in,
                    "output_tokens": turn_out,
                    "total_turn": turn_in + turn_out,
                    "session_total": total_input_tokens + total_output_tokens
                })

                # Check if Claude wants to use a tool
                if message.stop_reason == "tool_use":
                    # Add Claude's response (with tool_use) to conversation
                    conversation.append({"role": "assistant", "content": message.content})

                    # Execute all requested tools
                    tool_results = []
                    for block in message.content:
                        if block.type == "tool_use":
                            tool_name = block.name
                            tool_input = block.input
                            tool_id = block.id

                            total_tool_calls += 1

                            # Log tool call
                            log_entry(execution_log_path, "TOOL_CALL", {
                                "tool_name": tool_name,
                                "inputs": tool_input if tool_input else {},
                                "iteration": iteration,
                                "max_iterations": MAX_ITERATIONS
                            })

                            # Display tool call with parameters
                            if tool_input:
                                params_str = ", ".join(f"{k}={repr(v)}" for k, v in tool_input.items())
                                print(f"  [tool call] {tool_name}({params_str}) [iteration {iteration}/{MAX_ITERATIONS}]")
                            else:
                                print(f"  [tool call] {tool_name}() [iteration {iteration}/{MAX_ITERATIONS}]")

                            # Execute the tool with error handling
                            if tool_name in TOOL_FUNCTIONS:
                                try:
                                    # Call with parameters if any, otherwise call with no args
                                    if tool_input:
                                        result = TOOL_FUNCTIONS[tool_name](**tool_input)
                                    else:
                                        result = TOOL_FUNCTIONS[tool_name]()

                                    # Determine if result indicates an error (tool functions return error strings)
                                    is_error = isinstance(result, str) and result.startswith("Error:")
                                    status = "error" if is_error else "success"

                                    print(f"  [tool result] {result}")

                                    # Log tool result
                                    log_entry(execution_log_path, "TOOL_RESULT", {
                                        "tool_name": tool_name,
                                        "result": result,
                                        "status": status
                                    })

                                    # Send result back to Claude (including errors, so it can adapt)
                                    tool_results.append({
                                        "type": "tool_result",
                                        "tool_use_id": tool_id,
                                        "content": result
                                    })

                                except Exception as e:
                                    # Catch any unexpected exceptions during tool execution
                                    error_msg = f"Error executing {tool_name}: {str(e)}"
                                    print(f"  [tool error] {error_msg}")

                                    # Log the error
                                    log_entry(execution_log_path, "TOOL_RESULT", {
                                        "tool_name": tool_name,
                                        "result": error_msg,
                                        "status": "error"
                                    })

                                    # Send error back to Claude so it can adapt
                                    tool_results.append({
                                        "type": "tool_result",
                                        "tool_use_id": tool_id,
                                        "content": error_msg,
                                        "is_error": True
                                    })

                            else:
                                error_msg = f"Error: Unknown tool '{tool_name}'"
                                print(f"  [tool error] {error_msg}")

                                # Log tool result (error)
                                log_entry(execution_log_path, "TOOL_RESULT", {
                                    "tool_name": tool_name,
                                    "result": error_msg,
                                    "status": "error"
                                })

                                # Send error back to Claude
                                tool_results.append({
                                    "type": "tool_result",
                                    "tool_use_id": tool_id,
                                    "content": error_msg,
                                    "is_error": True
                                })

                    # Send tool results back to Claude
                    conversation.append({"role": "user", "content": tool_results})
                    # Loop continues - Claude will process tool results and respond

                else:
                    # Final response - extract text and display
                    reply_parts = []
                    for block in message.content:
                        if hasattr(block, 'text'):
                            reply_parts.append(block.text)

                    reply = "\n".join(reply_parts) if reply_parts else "(no text response)"

                    # Log assistant response
                    log_entry(execution_log_path, "ASSISTANT_RESPONSE", {
                        "text": reply,
                        "iteration": iteration
                    })

                    print(f"\nSoren: {reply}")
                    print(f"  [tokens] this turn: {turn_in} in + {turn_out} out = {turn_in + turn_out}"
                          f" | session: {total_input_tokens} in + {total_output_tokens} out"
                          f" = {total_input_tokens + total_output_tokens} total")
                    print(f"  [iterations] {iteration}/{MAX_ITERATIONS}\n")

                    conversation.append({"role": "assistant", "content": message.content})
                    break  # Exit tool use loop

            # Check if we hit max iterations without completing
            if iteration >= MAX_ITERATIONS and message.stop_reason == "tool_use":
                print(f"\n⚠️  WARNING: Reached maximum iterations ({MAX_ITERATIONS}) without completion.")
                print("The agent was still requesting tools when the limit was reached.")
                print("Consider increasing MAX_ITERATIONS or simplifying the task.\n")

        except httpx.ConnectError as e:
            error_msg = "Could not connect after multiple retry attempts. Check your internet connection."
            print(f"\n❌ Error: {error_msg}")
            log_entry(execution_log_path, "ERROR", {
                "error_type": "ConnectError",
                "message": error_msg,
                "retries_exhausted": True
            })
            conversation.pop()  # remove the failed user message

        except httpx.TimeoutException as e:
            error_msg = "Request timed out after multiple retry attempts."
            print(f"\n❌ Error: {error_msg}")
            log_entry(execution_log_path, "ERROR", {
                "error_type": "TimeoutException",
                "message": error_msg,
                "retries_exhausted": True
            })
            conversation.pop()

        except anthropic.APIConnectionError as e:
            error_msg = "API connection failed after multiple retry attempts."
            print(f"\n❌ Error: {error_msg}")
            log_entry(execution_log_path, "ERROR", {
                "error_type": "APIConnectionError",
                "message": error_msg,
                "retries_exhausted": True
            })
            conversation.pop()

        except anthropic.AuthenticationError as e:
            error_msg = "Invalid API key. Check your ANTHROPIC_API_KEY."
            print(f"\n❌ Fatal Error: {error_msg}")
            log_entry(execution_log_path, "ERROR", {
                "error_type": "AuthenticationError",
                "message": error_msg
            })
            sys.exit(1)

        except anthropic.RateLimitError as e:
            error_msg = "Rate limit exceeded even after retry attempts. Please wait before trying again."
            print(f"\n❌ Error: {error_msg}")
            log_entry(execution_log_path, "ERROR", {
                "error_type": "RateLimitError",
                "message": error_msg,
                "retries_exhausted": True
            })
            conversation.pop()

        except anthropic.InternalServerError as e:
            error_msg = "Server error persisted after retry attempts. Please try again later."
            print(f"\n❌ Error: {error_msg}")
            log_entry(execution_log_path, "ERROR", {
                "error_type": "InternalServerError",
                "message": error_msg,
                "retries_exhausted": True
            })
            conversation.pop()

        except anthropic.APIError as e:
            error_msg = f"API error — {e.message}"
            print(f"\n❌ Error: {error_msg}")
            log_entry(execution_log_path, "ERROR", {
                "error_type": "APIError",
                "message": error_msg
            })
            conversation.pop()

        except Exception as e:
            # Catch-all for any unexpected errors
            error_msg = f"Unexpected error: {type(e).__name__}: {str(e)}"
            print(f"\n❌ Error: {error_msg}")
            log_entry(execution_log_path, "ERROR", {
                "error_type": type(e).__name__,
                "message": str(e)
            })
            conversation.pop()

if __name__ == "__main__":
    main()
