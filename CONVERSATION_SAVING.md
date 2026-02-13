# Conversation Saving Feature

## Overview

Soren now automatically saves your complete conversation history after each session. This creates a persistent record of all interactions for review, debugging, and future reference.

## What Gets Saved

Every time you quit a Soren session, a timestamped JSON file is created containing:

### Metadata
- Session timestamp (start and end)
- Session duration
- Total user inputs
- Total tool calls
- Token usage (input, output, total)
- Model used

### Full Conversation History
- Every user message
- Every assistant response
- All tool calls and results
- Complete conversation flow

## File Location

Conversations are saved in:
```
~/Desktop/soren/conversations/
```

File naming format:
```
conversation_2026-02-11_14-30-45.json
```

## How to Use

### 1. Normal Usage
Just use Soren normally. When you quit, the conversation is automatically saved:

```bash
$ soren
You: Hello, what's the time?
Soren: [responds]
You: quit

📝 Conversation saved to: conversations/conversation_2026-02-11_14-30-45.json
Goodbye!
```

### 2. View Saved Conversations

List all saved conversations:
```bash
python3 view_conversation.py
```

View a specific conversation:
```bash
python3 view_conversation.py conversation_2026-02-11_14-30-45.json
```

### 3. Verify Installation

Run the test suite to verify everything works:
```bash
./test_conversation_e2e.sh
```

Or run unit tests only:
```bash
python3 test_conversation_saving.py
```

## File Format

Example JSON structure:

```json
{
  "metadata": {
    "timestamp": "2026-02-11T14:30:45.123456",
    "session_start": "2026-02-11T14:25:00",
    "session_end": "2026-02-11T14:30:45",
    "duration": "0:05:45",
    "total_user_inputs": 3,
    "total_tool_calls": 2,
    "total_input_tokens": 250,
    "total_output_tokens": 180,
    "total_tokens": 430,
    "model": "claude-sonnet-4-5-20250929"
  },
  "conversation": [
    {
      "role": "user",
      "content": "Hello, what's the time?"
    },
    {
      "role": "assistant",
      "content": [...]
    }
  ]
}
```

## Storage Impact

Typical file sizes:
- **Short session** (10-20 messages): ~20-50 KB
- **Medium session** (30-50 messages): ~100-200 KB
- **Long session** (100+ messages): ~500 KB - 1 MB

100 conversations ≈ **10-50 MB** total (negligible)

## Management

### View All Conversations
```bash
python3 view_conversation.py
```

### Delete Old Conversations
```bash
# Delete conversations older than 30 days
find conversations/ -name "*.json" -mtime +30 -delete
```

### Archive Conversations
```bash
# Compress old conversations
tar -czf conversations_archive_2026-02.tar.gz conversations/
```

## Use Cases

### 1. Review Past Decisions
Look back at what you discussed and why you made certain choices.

### 2. Debug Issues
See the exact sequence of events that led to a problem.

### 3. Build Context
Future enhancements could auto-load recent conversations for continuity.

### 4. Analytics
Track how you use the agent, which tools are called most, token usage patterns.

### 5. Documentation
Keep records of important conversations for project documentation.

## Future Enhancements

Possible future features:
- Auto-load recent context on startup
- Search across conversations
- Conversation analytics dashboard
- Resume from checkpoint
- Conversation compression for old files
- Auto-cleanup policies

## Success Criteria

✅ After quitting, conversation is saved to JSON file
✅ File contains complete conversation history
✅ Metadata includes session stats
✅ Can verify by reading the JSON file
✅ Minimal storage impact

## Troubleshooting

### "No conversations directory found"
- Normal on first run. Directory will be created automatically when you quit your first session.

### "Error saving conversation"
- Check disk space
- Verify write permissions on the soren directory

### Large file sizes
- Very long conversations with lots of code can be 2-3 MB
- Still negligible, but you can manually delete old files if needed

## Technical Details

Implementation location: `hello_claude.py`

Key functions:
- `create_conversation_dir()` - Creates the conversations directory
- `save_conversation()` - Saves conversation and metadata to JSON
- Called automatically in the quit handler

The feature integrates seamlessly with existing logging and doesn't affect performance.
