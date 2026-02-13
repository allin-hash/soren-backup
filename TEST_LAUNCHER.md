# Test the Soren Launcher

## Quick Test

Run this in your terminal:

```bash
# Reload shell configuration
source ~/.zshrc

# Verify the alias is loaded
which soren

# Expected output:
# soren: aliased to cd /Users/siddhaperformance/Desktop/soren && python3 hello_claude.py
```

If you see the alias output, you're ready!

## Try It

From **any directory**:

```bash
# Go somewhere else first
cd ~

# Now launch Soren with just one word
soren
```

You should see:
```
Execution log: logs/soren_execution_log_YYYY-MM-DD_HH-MM-SS.log
Soren is ready. Type 'quit' to exit.

You: _
```

## Test Interaction

Try asking Soren something:
```
You: What time is it?

[tool call] get_current_time() [iteration 1/10]
[tool result] Monday, February 10, 2026 at 3:45:00 PM

Soren: It's currently Monday, February 10, 2026 at 3:45:00 PM.

You: quit
Goodbye!
```

## Success! ✅

If that worked, you can now use `soren` from anywhere.

## Comparison

**Old way:**
```bash
cd /Users/siddhaperformance/Desktop/soren
python3 hello_claude.py
```

**New way:**
```bash
soren
```

Much better! 🎉
