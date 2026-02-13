#!/usr/bin/env python3
"""Soren -- conversational AI with identity and purpose."""

import os
import sys
import json
import time
from datetime import datetime
from dotenv import load_dotenv
import anthropic
import httpx

# Load API key from .env
load_dotenv()

# Check for API key before doing anything else
if not os.environ.get("ANTHROPIC_API_KEY"):
    print("Error: No API key found.")
    print("Set ANTHROPIC_API_KEY in your .env file or environment.")
    sys.exit(1)

# Load Soren's system prompt from file
PROMPT_PATH = os.path.expanduser("~/Desktop/soren_system_prompt_v01.txt")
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

# Tool execution functions
def get_current_time():
    """Returns the current date and time."""
    now = datetime.now()
    return now.strftime("%A, %B %d, %Y at %I:%M:%S %p")

def read_file(filepath):
    """Reads and returns the contents of a file."""
    try:
        # Expand user home directory if present (~)
        expanded_path = os.path.expanduser(filepath)
        with open(expanded_path, "r") as f:
            content = f.read()
        return content
    except FileNotFoundError:
        return f"Error: File not found at '{filepath}'"
    except PermissionError:
        return f"Error: Permission denied when reading '{filepath}'"
    except IsADirectoryError:
        return f"Error: '{filepath}' is a directory, not a file"
    except Exception as e:
        return f"Error reading file: {str(e)}"

def confirm_dangerous_operation(operation_type, details, log_path=None):
    """
    Prompt the user for confirmation before executing a dangerous operation.

    Args:
        operation_type: Type of operation (e.g., "FILE_WRITE", "FILE_DELETE")
        details: Dictionary with operation details (e.g., filepath, content preview)
        log_path: Optional path to execution log file

    Returns:
        True if user confirms with 'y', False otherwise
    """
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

def write_file(filepath, content):
    """Creates or overwrites a file with the given content."""
    try:
        # Expand user home directory if present (~)
        expanded_path = os.path.expanduser(filepath)

        # Ask for confirmation before writing
        if not confirm_dangerous_operation("FILE_WRITE", {
            "filepath": filepath,
            "content": content
        }, log_path=execution_log_path):
            return f"Cancelled: File write operation cancelled by user for '{filepath}'"

        with open(expanded_path, "w") as f:
            f.write(content)
        return f"Success: File written to '{filepath}'"
    except PermissionError:
        return f"Error: Permission denied when writing to '{filepath}'"
    except IsADirectoryError:
        return f"Error: '{filepath}' is a directory, not a file"
    except Exception as e:
        return f"Error writing file: {str(e)}"

# =============================================================================
# RETRY LOGIC FOR TRANSIENT FAILURES
# =============================================================================

def is_transient_error(exception):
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

def retry_with_backoff(func, max_retries=3, initial_delay=1.0):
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
# EXECUTION LOGGING SYSTEM
# =============================================================================

def create_log_file():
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

def log_entry(log_path, entry_type, data):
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
                # Log session end
                session_duration = datetime.now() - session_start_time
                log_entry(execution_log_path, "SESSION_END", {
                    "total_inputs": total_user_inputs,
                    "total_tool_calls": total_tool_calls,
                    "total_tokens": total_input_tokens + total_output_tokens,
                    "duration": str(session_duration).split('.')[0]  # Remove microseconds
                })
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

if __name__ == "__main__":
    main()
