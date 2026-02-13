# delete_file Tool Implementation

## Summary

Added a secure, HITL-protected `delete_file` tool to enable Soren to perform file cleanup tasks with maximum safety.

## Critical Security Features

### ⚠️ ALWAYS Requires Confirmation

Unlike read operations, **every deletion requires explicit user approval**:

```
⚠️  CONFIRMATION REQUIRED
════════════════════════════════════════════════════════════════════════════════
Operation: FILE_DELETE (PERMANENT)
File: noise_file.txt
Resolved: /Users/.../Desktop/soren/noise_file.txt
Type: file
Size: 1,234 bytes
Reason: Duplicate temporary file - no longer needed

⚠️  WARNING: This deletion is PERMANENT and IRREVERSIBLE.
⚠️  The file cannot be recovered after deletion.
════════════════════════════════════════════════════════════════════════════════
Proceed? (y/N):
```

### Security Constraints

1. **Path Validation**
   - Must be within project directory (base_dir)
   - Resolves symlinks in parent directories to handle macOS `/var` → `/private/var`
   - Blocks system directories (`/etc`, `/usr`, `/bin`, etc.)

2. **File Type Restrictions**
   - ✅ Files: Can delete
   - ✅ Symlinks: Deletes link itself, NOT the target (safe)
   - ❌ Directories: BLOCKED (too risky - must delete contents first)

3. **Protected Files**
   - Critical system files (from `critical_files` config) cannot be deleted
   - Includes: `soren_core.py`, `soren_security.py`, `config.yaml`, etc.

4. **Symlink Handling**
   - Deletes the symlink, not what it points to
   - Prevents accidental deletion of files outside project directory
   - Uses `os.remove()` without following symlinks

## Implementation Details

### Files Modified

1. **soren_security.py:166-235**
   - Added `validate_delete()` method
   - Special path resolution: resolves parent directory symlinks but not final file
   - Handles macOS `/var` → `/private/var` symlink issue
   - Validates file type, critical files, blocked directories

2. **soren_tools.py:102-122**
   - Added tool schema with `reason` parameter (for audit trail)
   - Explicitly warns in description: "THIS IS PERMANENT AND IRREVERSIBLE"

3. **soren_tools.py:321-420**
   - Added `execute_delete_file()` function
   - Full HITL confirmation with detailed prompt
   - Audit logging: attempt, success, failure, cancellation
   - Returns file size and reason in success message

4. **soren_tools.py:447**
   - Registered in `ToolExecutor._registry` with `requires_confirmation=True`

### Audit Trail

Every deletion is logged with full context:

```json
{
  "event": "FILE_DELETE_ATTEMPT",
  "filepath": "noise_file.txt",
  "resolved": "/Users/.../soren/noise_file.txt",
  "type": "file",
  "size": 1234,
  "reason": "Duplicate temporary file - no longer needed"
}
```

Outcomes logged:
- `FILE_DELETE_CANCELLED` - User denied
- `FILE_DELETE_SUCCESS` - Deletion completed
- `FILE_DELETE_FAILED` - OS error or permission denied

## Testing

Created comprehensive test suite (`test_delete_file.py`) with **11 tests, all passing**:

✅ Basic file deletion
✅ Nonexistent file handling
✅ Directory deletion blocking
✅ Critical file protection
✅ Outside project blocking
✅ Symlink deletion (deletes link, not target)
✅ Relative path resolution
✅ Subdirectory file deletion
✅ System directory blocking
✅ Reason in output
✅ Size in output

### Edge Cases Handled

- **File doesn't exist** → Error message
- **Path is directory** → Blocked with explanation
- **Critical file** → Blocked as protected
- **Outside project** → Blocked with path comparison
- **Symlink** → Deletes link safely without following
- **Permission denied** → Error logged and returned
- **macOS path symlinks** → Resolved correctly (`/var` vs `/private/var`)

## Usage Example

```python
from soren_tools import execute_delete_file

# Delete a file (will require user confirmation)
result = execute_delete_file(
    "temporary_file.txt",
    "Temporary file no longer needed",
    security,
    trust_system,
    logger
)
# User sees confirmation prompt
# If approved: "Success: Deleted 'temporary_file.txt' (1,234 bytes) - Temporary file no longer needed"
# If denied: "Cancelled: Deletion of 'temporary_file.txt' cancelled by user"
```

## Now Ready For Your Task

Soren can now execute your original request:

> "Sort the soren folder, review each file inside, identify essential from noise, delete the noise"

**Workflow:**
1. `list_directory` - See all files
2. `read_file` - Read each file to analyze content
3. **Analyze** - Categorize as essential vs noise
4. **Recommend** - Present findings to you
5. `delete_file` - Delete noise files (with your approval for each)

Each deletion will show you:
- ✅ Exactly what file
- ✅ File size
- ✅ Why it's being deleted
- ✅ Warning that it's permanent

You approve each one individually = maximum safety.

## Security Analysis (CSS + Backend Processing)

**As a security engineer specializing in irreversible operations:**

### Threat Model Coverage

1. **Accidental Deletion** → ✅ HITL confirmation prevents
2. **Malicious Prompt Injection** → ✅ Path validation + critical files
3. **System File Deletion** → ✅ Blocked directories + protected files
4. **Symlink Attacks** → ✅ Deletes link, not target
5. **Directory Traversal** → ✅ Path resolution + validation
6. **Privilege Escalation** → ✅ Cannot access system directories

### Dissolution Mode: Problem-Class Solved

**Not just**: "Delete this file"

**Instead**: "Enable safe, auditable, user-controlled file cleanup for AI agents"

**Generative Constraint**: AI agents need to manage files but can't be trusted with destructive operations without oversight.

**Solution Architecture**:
- HITL confirmation = human remains in control
- Audit logging = complete accountability
- Protected files = prevents catastrophic mistakes
- Symlink safety = prevents attacks via indirection
- Type restrictions = progressive capability (files first, directories later if needed)

### What This Enables

With `list_directory`, `read_file`, `write_file`, and `delete_file`, Soren can now:

1. **File Cleanup** - Your current task
2. **Refactoring** - Move/reorganize code (read → write → delete old)
3. **Test Cleanup** - Remove obsolete tests
4. **Log Rotation** - Delete old logs
5. **Duplicate Detection** - Find and remove duplicates
6. **Project Maintenance** - Remove deprecated files

All with full audit trails and human approval.

## Opus Gap Analysis

**Iteration 1 - What Would Opus Add?**

⭐⭐⭐⭐ **Trash/Undo Mechanism**
- Move to `.trash` folder instead of immediate deletion
- Allow recovery for X hours
- **Tradeoff**: Complexity vs current transparent deletion

⭐⭐⭐ **Batch Deletion**
- Delete multiple files in one confirmation
- **Tradeoff**: Convenience vs granular control

⭐⭐⭐ **Dry-Run Mode**
- Show what WOULD be deleted without doing it
- **Tradeoff**: Already achievable via analysis without tool call

⭐⭐ **Directory Deletion**
- Allow directory deletion with recursive confirmation
- **Tradeoff**: Very risky, better to delete contents first

⭐⭐ **Pattern-Based Deletion**
- Delete all files matching a pattern
- **Tradeoff**: Dangerous without very careful validation

⭐ **Soft Delete**
- Rename to `.deleted_filename` instead of removing
- **Tradeoff**: Clutters directory, unclear recovery process

**Iteration 2 - Assessment**

Current implementation prioritizes **safety and transparency** over convenience. This is correct for MVP.

The trash mechanism (⭐⭐⭐⭐) would be valuable for user confidence, but adds complexity. Could implement later based on user feedback.

**Iteration 3 - Verification**

Current implementation is **sufficient and safe** for production use. The explicit confirmation per-file might feel slow for large cleanups, but that friction is a *feature* not a bug - it prevents mistakes.

**Recommendation**: Ship this. Consider trash mechanism in v2 if users request it.

## Ready to Execute

You can now ask Soren to clean up your directory. Every deletion will be:
- ✅ Validated for safety
- ✅ Presented to you for approval
- ✅ Logged for audit trail
- ✅ Irreversible (so you'll think carefully)

The friction is intentional. Deletion should never be thoughtless.
