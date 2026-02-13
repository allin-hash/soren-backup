# Soren Execution Logging - Quick Reference

## What Gets Logged

Every Soren session automatically creates a complete audit trail with:

- ✅ Every user input
- ✅ Every API call to Claude
- ✅ Every tool call (name, arguments, iteration)
- ✅ Every tool result (output, status)
- ✅ Every assistant response
- ✅ Token usage (per turn and session totals)
- ✅ Errors and exceptions
- ✅ Session summary (inputs, tool calls, tokens, duration)

All entries include **millisecond-precision timestamps**.

---

## Quick Start

### 1. Run Soren
```bash
python3 hello_claude.py
```

First line shows log file location:
```
Execution log: logs/soren_execution_log_2026-02-09_14-30-00.log
```

### 2. Use Soren Normally
```
You: What time is it?
  [tool call] get_current_time() [iteration 1/10]
  [tool result] Sunday, February 09, 2026 at 02:30:05 PM

Soren: The current time is...
```

### 3. Exit
```
You: quit
Goodbye!
```

### 4. View the Log
```bash
./view_logs.sh
```

---

## Viewing Logs

### Using the Helper Script

```bash
# View latest log
./view_logs.sh

# View latest log (explicit)
./view_logs.sh -l

# View all logs
./view_logs.sh -a

# View specific log by number
./view_logs.sh 2    # Second-most recent
```

### Manual Viewing

```bash
# List all logs (newest first)
ls -lt logs/

# View most recent
ls -t logs/ | head -1 | xargs -I {} cat logs/{}

# View specific log
cat logs/soren_execution_log_2026-02-09_14-30-00.log

# Tail latest log in real-time (if running Soren in another terminal)
tail -f logs/soren_execution_log_*.log
```

---

## Searching Logs

### Find Specific Events

```bash
# All tool calls
grep "TOOL_CALL" logs/*.log

# All tool results
grep "TOOL_RESULT" logs/*.log

# Specific tool usage
grep -A 3 "Tool: read_file" logs/*.log

# Errors only
grep "ERROR" logs/*.log

# Session summaries
grep "SESSION_END" logs/*.log
```

### Token Analysis

```bash
# All token usage
grep "TOKEN_USAGE" logs/*.log

# Session totals
grep "Session total:" logs/*.log

# Final session costs
grep "Total tokens used:" logs/*.log
```

### Time-Based Search

```bash
# Find actions at specific time
grep "2026-02-09 14:30" logs/*.log

# Find sessions on specific date
ls logs/soren_execution_log_2026-02-09*.log
```

---

## Log Entry Types

| Type | What It Logs |
|------|--------------|
| `USER_INPUT` | User's message |
| `API_CALL` | Iteration, model, stop reason |
| `TOKEN_USAGE` | Input/output tokens, totals |
| `TOOL_CALL` | Tool name, inputs, iteration |
| `TOOL_RESULT` | Output, success/error status |
| `ASSISTANT_RESPONSE` | Soren's final response |
| `ERROR` | Error type and message |
| `SESSION_END` | Session statistics |

---

## Example Log Snippet

```
[2026-02-09 14:30:05.236] TOOL_CALL
  Tool: read_file
  Iteration: 1/10
  Inputs:
    filepath: test_data.txt

[2026-02-09 14:30:05.237] TOOL_RESULT
  Tool: read_file
  Result: Sample data for testing
  Status: success
```

---

## Testing

### Quick Test

```bash
# View test guide
python3 test_execution_logging.py

# Verify implementation
python3 verify_logging_setup.py
```

### Test Scenarios

1. **Single tool:** `"What time is it?"`
2. **Tool chain:** `"Read test_data.txt and write a summary to summary.txt"`
3. **Multiple interactions:** Have a conversation, then `quit`
4. **Check the log:** `./view_logs.sh`

---

## Log File Format

### Header
```
================================================================================
SOREN EXECUTION LOG
================================================================================
Session started: 2026-02-09 14:30:00
================================================================================
```

### Entry Format
```
[YYYY-MM-DD HH:MM:SS.mmm] ENTRY_TYPE
  Key: Value
  Key: Value
```

### Footer
```
[YYYY-MM-DD HH:MM:SS.mmm] SESSION_END
  Total user inputs: N
  Total tool calls: N
  Total tokens used: N
  Session duration: HH:MM:SS
```

---

## Resource Usage

- **Disk:** 5-20 KB per typical session
- **Performance:** ~1-2ms per log entry (negligible)
- **Memory:** Zero overhead (direct file writes)

---

## Tips

1. **Log rotation:** Logs accumulate over time. Manually archive/delete old logs as needed:
   ```bash
   # Archive logs older than 30 days
   find logs/ -name "*.log" -mtime +30 -exec mv {} logs/archive/ \;

   # Delete old logs
   find logs/ -name "*.log" -mtime +30 -delete
   ```

2. **Share logs:** Logs are plain text - easy to share for debugging:
   ```bash
   # Copy to clipboard (macOS)
   cat logs/soren_execution_log_*.log | pbcopy
   ```

3. **Analyze patterns:** Use standard Unix tools:
   ```bash
   # Count tool calls per session
   grep "TOOL_CALL" logs/*.log | wc -l

   # Most used tools
   grep "Tool:" logs/*.log | sort | uniq -c | sort -rn
   ```

---

## Troubleshooting

### No logs directory?
```bash
# Auto-created on first run of hello_claude.py
# Or create manually:
mkdir logs
```

### Can't find latest log?
```bash
# List all logs by date
ls -lt logs/

# Or use the helper
./view_logs.sh
```

### Log file is huge?
Long values are auto-truncated:
- Tool inputs: 200 chars
- Tool results: 500 chars
- User inputs: 300 chars

If still too large, consider implementing log rotation (future enhancement).

---

## Documentation

- **Full documentation:** `EXECUTION_LOGGING.md`
- **Implementation summary:** `TASK_5.2_COMPLETE.md`
- **Test guide:** `python3 test_execution_logging.py`

---

## Quick Commands Cheat Sheet

```bash
# Run Soren (creates log)
python3 hello_claude.py

# View latest log
./view_logs.sh

# View all logs
./view_logs.sh -a

# List logs
ls -lt logs/

# Search for tool calls
grep "TOOL_CALL" logs/*.log

# Search for errors
grep "ERROR" logs/*.log

# Verify logging is working
python3 verify_logging_setup.py

# Run test guide
python3 test_execution_logging.py

# Count total tool calls across all logs
grep -c "TOOL_CALL" logs/*.log
```

---

**Ready to use!** Every Soren session now creates a complete, timestamped audit trail automatically.
