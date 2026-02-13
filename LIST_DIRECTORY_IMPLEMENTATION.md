# list_directory Tool Implementation

## Summary

Added a secure `list_directory` tool to Soren that lists directory contents with the same rigorous security validation as `read_file`.

## Implementation Details

### Files Modified

1. **soren_security.py** (lines 118-164)
   - Added `validate_list_directory()` method
   - Added `is_path_allowed()` helper for symlink target validation
   - Validates directory exists, is a directory, and is within allowed paths

2. **soren_tools.py** (lines 79-100, 220-319, 347)
   - Added tool schema for `list_directory`
   - Added `execute_list_directory()` execution function
   - Registered in `ToolExecutor._registry` as read-only (no HITL confirmation)

### Security Features

**Path Validation:**
- Resolves paths (handles `~`, symlinks, relative paths)
- Checks against blocked system directories (`/etc`, `/var`, `/usr`, etc.)
- Ensures path is within project directory

**Symlink Handling:**
- Detects symlinks vs files vs directories
- Validates symlink targets against security boundaries
- Labels symlinks that point outside project or to blocked directories
- Uses `follow_symlinks=False` to prevent accessing external files

**Error Handling:**
- Gracefully handles permission errors on individual entries
- Reports broken symlinks
- Validates directory exists before listing
- Rejects file paths (must be a directory)

### Output Format

```
Contents of '.' (92 entries):
--------------------------------------------------------------------------------
   Size (bytes)  Type                            Name
--------------------------------------------------------------------------------
             96  directory                       .claude
         10,244  file                            .DS_Store
            127  symlink                         link_to_file.txt
              0  symlink (target outside project) dangerous_link
              0  symlink (broken)                broken_link
--------------------------------------------------------------------------------
Total size: 123,456 bytes
```

**Features:**
- Human-readable size formatting with commas
- Entry count in header
- Sorted output (directories first, then files, then symlinks, alphabetically within each group)
- Type indicators (file, directory, symlink, symlink with warnings, other, error)
- Total size calculation

### Testing

Created comprehensive test suite (`test_list_directory.py`) with 12 tests:

✅ Basic directory listing
✅ Empty directories
✅ Subdirectory listing
✅ Nonexistent path handling
✅ File path rejection (not a directory)
✅ Blocked directory validation
✅ Paths outside project
✅ Symlink to allowed files
✅ Symlink outside project flagging
✅ Relative path resolution
✅ Size reporting
✅ Entry sorting

**All tests pass.**

### Security Analysis (CSS + Backend Processing)

**Threat Model Coverage:**

1. **Path Traversal:** ✅ Prevented by path resolution + validation
2. **Information Disclosure:** ✅ Symlink targets validated before revealing
3. **System Directory Access:** ✅ Blocked via blocked_directories config
4. **Permission Escalation:** ✅ Uses `follow_symlinks=False`, validates targets
5. **DOS via Large Directories:** ⚠️ Acceptable risk for local single-user agent

**Edge Cases Handled:**

- Empty directories → Returns "Directory is empty"
- Permission denied on directory → Error message
- Permission denied on individual entries → Marks as "error (permission denied)"
- Broken symlinks → Marks as "symlink (broken)"
- Symlinks to blocked paths → Marks as "symlink (target outside project)"
- Non-existent paths → Error message
- File paths → Error message "Not a directory"

### Usage Example

```python
from soren_tools import execute_list_directory

# List current directory
result = execute_list_directory(".", security)

# List subdirectory
result = execute_list_directory("logs", security)

# Relative paths work
result = execute_list_directory("../other_project", security)  # Fails if outside base_dir
```

### Integration with Soren

The tool is now available to the Claude API via the tool schema:

```json
{
  "name": "list_directory",
  "description": "Lists the contents of a directory...",
  "input_schema": {
    "type": "object",
    "properties": {
      "path": {
        "type": "string",
        "description": "The directory path to list"
      }
    },
    "required": ["path"]
  }
}
```

**Trust System Integration:**
- Registered as read-only operation (no HITL confirmation required)
- Tracked by trust system like other tools
- Confidence builds with successful uses

## Dissolution Mode Analysis

**Problem-CLASS Solved:**

Not just "list this directory" → **"Enable safe file system exploration for AI agents"**

**Generative Constraint Addressed:**

The constraint was: "AI agents need to explore file systems but can't be trusted with unrestricted access"

**Solution:**
- Validation framework that works for ANY file system operation
- Symlink handling prevents entire class of path traversal attacks
- Explicit type detection prevents misuse (trying to list a file)
- Security validator is extensible for future operations (delete, move, etc.)

**Trajectory vs. Immediate Need:**

This implementation doesn't just add directory listing. It establishes patterns for:
1. How to validate file system operations
2. How to handle symlinks securely
3. How to format structured output
4. How to integrate with existing security/trust systems

Future file operations (delete, copy, move, execute) can follow this pattern.

## What Opus 4.6 Would Have Added

**Iteration 1 Gap Analysis:**

1. ⭐⭐⭐⭐ **Metadata richness**: Could add modification time, permissions, owner
2. ⭐⭐⭐ **Recursive option**: Flag to list subdirectories recursively (with depth limit)
3. ⭐⭐⭐ **Filtering**: Pattern matching (glob-style) to filter results
4. ⭐⭐ **Hidden files**: Explicit flag to show/hide dotfiles
5. ⭐⭐ **Performance**: For very large dirs, pagination or entry limits
6. ⭐ **Colorized output**: If terminal supports it (low priority for AI use)

**Iteration 2 Assessment:**

- Items 1-3 are high-value additions but increase complexity
- Current implementation handles core use case well
- Can add these iteratively based on actual usage patterns
- Over-engineering risk if we add all now without proven need

**Iteration 3 Verification:**

Current implementation is **sufficient for MVP**. The security model is sound, testing is comprehensive, and it integrates cleanly with existing systems.

**Recommendation:** Ship this. Add enhancements based on real-world usage.
