# Human-in-the-Loop (HITL) Confirmation System

## Overview

Soren now includes a safety feature that requires human approval before executing dangerous operations. This prevents accidental data loss and gives you full control over what the agent does.

## What Operations Require Confirmation?

Currently, the following operations require explicit user approval:

- **File Writes** - Creating new files or overwriting existing files

Future operations that may require confirmation:
- File deletions
- Directory removals
- System command execution

## How It Works

### 1. **Soren Proposes an Action**

When Soren wants to write a file, it will:
1. Pause execution
2. Display a detailed confirmation dialog
3. Wait for your approval

### 2. **Confirmation Dialog**

The dialog shows:
- **Operation type** (e.g., FILE_WRITE)
- **File path** being affected
- **Action** (CREATE new file or OVERWRITE existing file)
- **Content preview** (first 200 characters)
- **Content length** (total character count)

Example:
```
============================================================
⚠️  CONFIRMATION REQUIRED
============================================================
Operation: FILE_WRITE
File: /Users/you/Documents/test.txt
Action: OVERWRITE existing file
Content preview:
Hello, this is the new content that will replace...
Content length: 250 characters
============================================================
Proceed with this operation? (y/N):
============================================================
```

### 3. **Making a Decision**

- **Type `y`** (lowercase) to **approve** the operation
- **Type anything else** or **press Enter** to **deny** the operation

The default is to DENY - this means if you accidentally press Enter, the operation will be cancelled.

### 4. **What Happens Next**

**If you approve (`y`):**
- The operation executes immediately
- Soren continues with its task
- The decision is logged

**If you deny (anything else):**
- The operation is cancelled
- Soren receives a cancellation message
- Soren can adjust its approach or ask for clarification
- The decision is logged

## Examples

### Example 1: Approving a File Write

```
You: Create a poem and save it to poem.txt

Soren: [thinking...] I'll write a poem and save it.
  [tool call] write_file(filepath='poem.txt', content='Roses are red...')

============================================================
⚠️  CONFIRMATION REQUIRED
============================================================
Operation: FILE_WRITE
File: poem.txt
Action: CREATE new file
Content preview:
Roses are red, violets are blue,
This is a poem, written for you.
Content length: 65 characters
============================================================
Proceed with this operation? (y/N): y
============================================================

  [tool result] Success: File written to 'poem.txt'

Soren: I've created your poem and saved it to poem.txt!
```

### Example 2: Denying a File Write

```
You: Update config.json with new settings

Soren: [thinking...] I'll update the config file.
  [tool call] write_file(filepath='config.json', content='{"setting": "value"}')

============================================================
⚠️  CONFIRMATION REQUIRED
============================================================
Operation: FILE_WRITE
File: config.json
Action: OVERWRITE existing file
Content preview:
{"setting": "value"}
Content length: 20 characters
============================================================
Proceed with this operation? (y/N): n
============================================================

  [tool result] Cancelled: File write operation cancelled by user for 'config.json'

Soren: I understand you don't want to proceed with that change.
       Would you like me to modify the configuration differently?
```

## Logging

All confirmation decisions are logged to the execution log:

```
[2026-02-10 10:30:15.123] CONFIRMATION
  Operation: FILE_WRITE
  Decision: APPROVED
  Details: poem.txt
```

or

```
[2026-02-10 10:30:15.123] CONFIRMATION
  Operation: FILE_WRITE
  Decision: DENIED
  Details: config.json
```

You can review all confirmations by checking the execution logs in the `logs/` directory.

## Testing

To test the HITL confirmation system:

```bash
python3 test_hitl_confirmation.py
```

This will run automated tests to ensure the confirmation system works correctly.

## Why This Matters

This feature is crucial for safety because:

1. **Prevents Accidental Overwrites** - You'll be warned before existing files are modified
2. **Gives You Control** - Soren proposes, you approve
3. **Builds Trust** - You can see exactly what will happen before it happens
4. **Maintains Transparency** - All decisions are logged for review

## Future Enhancements

Planned improvements:
- Confirmation for file deletions
- Confirmation for dangerous bash commands
- Confirmation for API calls to external services
- Customizable confirmation rules (e.g., "always allow writes to /tmp")
- Batch approval for multiple similar operations
