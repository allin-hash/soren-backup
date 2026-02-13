# Complete Testing Guide - Autonomous Agent Loop

## Prerequisites

1. **Check you have the API key:**
   ```bash
   cat .env | grep ANTHROPIC_API_KEY
   ```
   If not found, create `.env` file with your key.

2. **Verify test files exist:**
   ```bash
   ls -la test_data.txt poem.txt
   ```
   Both should exist (they do in your repo).

---

## Step 1: Automated Verification

Run the verification script to confirm implementation is correct:

```bash
cd ~/Desktop/soren
./verify_loop.sh
```

**Expected output:**
```
✅ MAX_ITERATIONS constant found
✅ Iteration counter initialized
✅ Iteration tracking displayed
✅ Max iterations warning present
✅ Loop uses iteration limit
```

**If all pass → implementation is correct**

---

## Step 2: Manual Testing - Three Scenarios

### Test A: Single Tool (1 iteration)

**Start Soren:**
```bash
python3 hello_claude.py
```

**Command to type:**
```
What time is it?
```

**What to look for:**
```
  [tool call] get_current_time() [iteration 1/10]
  [tool result] Sunday, February 09, 2026 at 10:30:15 AM

Soren: It's currently Sunday, February 09, 2026 at 10:30:15 AM.
  [tokens] this turn: 245 in + 67 out = 312 | session: 245 in + 67 out = 312 total
  [iterations] 1/10
```

**✅ Pass if you see:**
- `[iteration 1/10]` marker on tool call
- `[iterations] 1/10` in final summary
- Clean exit after 1 iteration

---

### Test B: Tool Chain (2-3 iterations)

**Command to type:**
```
Read test_data.txt and write a 2-sentence summary to summary.txt
```

**What to look for:**
```
  [tool call] read_file(filepath='test_data.txt') [iteration 1/10]
  [tool result] The Soren Project - 90 Day Build...

  [tool call] write_file(filepath='summary.txt', content='...') [iteration 2/10]
  [tool result] Success: File written to 'summary.txt'

Soren: I've read the file and created a summary in summary.txt...
  [tokens] ...
  [iterations] 2/10
```

**✅ Pass if you see:**
- `[iteration 1/10]` for read_file
- `[iteration 2/10]` for write_file
- `[iterations] 2/10` in final summary
- No user prompts between tool calls (autonomous)

**Verify the file was created:**
```bash
cat summary.txt
```

---

### Test C: Complex Multi-Step (3-5 iterations)

**Command to type:**
```
Read poem.txt, count how many lines it has, then write the count to a file called line_count.txt
```

**What to look for:**
```
  [tool call] read_file(filepath='poem.txt') [iteration 1/10]
  [tool result] Logic flows through keys...

  [tool call] write_file(filepath='line_count.txt', content='7') [iteration 2/10]
  [tool result] Success: File written to 'line_count.txt'

Soren: The poem has 7 lines. I've saved the count to line_count.txt.
  [tokens] ...
  [iterations] 2/10
```

**✅ Pass if you see:**
- Multiple iterations (2-3)
- Each tool call shows incrementing iteration count
- Final summary shows correct total iterations
- All steps completed autonomously

**Verify the result:**
```bash
cat line_count.txt
```

---

### Test D: Max Iterations Warning (Edge Case)

This is harder to trigger naturally with only 3 tools. To test this, you'd need to temporarily lower MAX_ITERATIONS:

**Option 1: Modify the code temporarily**
```bash
# Edit hello_claude.py line 138
# Change: MAX_ITERATIONS = 10
# To:     MAX_ITERATIONS = 1
```

Then run:
```
Read test_data.txt and write a summary to summary.txt
```

**Expected:**
```
  [tool call] read_file(filepath='test_data.txt') [iteration 1/1]
  [tool result] ...

⚠️  WARNING: Reached maximum iterations (1) without completion.
The agent was still requesting tools when the limit was reached.
Consider increasing MAX_ITERATIONS or simplifying the task.
```

**After testing, restore:**
```bash
# Change back to: MAX_ITERATIONS = 10
```

**Option 2: Skip this test**
With only 3 simple tools, you're unlikely to hit 10 iterations naturally. The warning logic is verified by the verification script.

---

## Step 3: Comprehensive Test Session

Run all tests in one session to verify conversation persistence:

```bash
python3 hello_claude.py
```

**Type these commands one after another:**

```
1. What time is it?
2. Read test_data.txt
3. Write a haiku about the Soren project to haiku.txt
4. Read haiku.txt and tell me what you think
5. quit
```

**What to verify:**
- Each command shows iteration counts
- Iteration numbers reset for each user message
- Session token count accumulates
- Conversation memory persists (Soren remembers context)
- All tool calls complete successfully

---

## Step 4: Verify Implementation Details

### Check the code changes:

```bash
grep -A 5 "MAX_ITERATIONS = 10" hello_claude.py
```

**Should show:**
```python
MAX_ITERATIONS = 10
iteration = 0

while iteration < MAX_ITERATIONS:
    iteration += 1
```

### Check iteration display:

```bash
grep "iteration.*MAX_ITERATIONS" hello_claude.py
```

**Should show lines like:**
```python
print(f"  [tool call] {tool_name}({params_str}) [iteration {iteration}/{MAX_ITERATIONS}]")
```

---

## Expected Results Summary

| Test | Iterations | Key Check |
|------|-----------|-----------|
| Single tool | 1 | `[iteration 1/10]` displayed |
| Tool chain | 2-3 | Multiple iterations, autonomous |
| Multi-step | 3-5 | Complex chain completes |
| Max warning | N/A | Warning displays if limit hit |

---

## Troubleshooting

### "Error: No API key found"
```bash
echo 'ANTHROPIC_API_KEY=your-key-here' > .env
```

### "Error: System prompt not found"
Check if `~/Desktop/soren_system_prompt_v01.txt` exists.

### No iteration counters showing
- Run `./verify_loop.sh` to check implementation
- Verify you're running the correct `hello_claude.py` file

### Tools not executing
- Check file paths are correct
- Verify test files exist: `ls test_data.txt poem.txt`

---

## Success Checklist

After completing all tests, you should have verified:

- [ ] Automated verification passes (`./verify_loop.sh`)
- [ ] Single tool call shows `[iteration 1/10]`
- [ ] Multi-tool chain shows incrementing iterations
- [ ] No user prompts between tool calls (autonomous)
- [ ] Final summary shows `[iterations] N/10`
- [ ] Files created by write_file exist and contain correct content
- [ ] Session persists across multiple commands
- [ ] Code inspection confirms MAX_ITERATIONS = 10

---

## Quick Test (5 minutes)

If you just want to verify it works:

```bash
# 1. Run verification
./verify_loop.sh

# 2. Start Soren
python3 hello_claude.py

# 3. Type this:
Read test_data.txt and write a summary to summary.txt

# 4. Look for:
#    - [iteration 1/10] on first tool
#    - [iteration 2/10] on second tool
#    - [iterations] 2/10 in final summary

# 5. Verify file created:
cat summary.txt

# 6. Exit:
quit
```

**If all those work → implementation is fully functional** ✅

---

## What Success Looks Like

**Before (old behavior):**
- Tools execute, but no iteration tracking
- No safety limits
- Could loop infinitely

**After (new behavior):**
- Clear iteration markers: `[iteration N/10]`
- Max 10 iterations per turn
- Warning if limit reached
- Transparent progress tracking

You should see the iteration counter increment with EVERY tool call, and the loop should exit cleanly when Claude provides a final response.
