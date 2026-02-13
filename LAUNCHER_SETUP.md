# Soren Launcher - Quick Start Guide

## ✅ Setup Complete

You can now start Soren by simply typing `soren` from anywhere!

---

## How to Use

### Quick Start

From **any directory**, just type:
```bash
soren
```

That's it! No need to navigate to the soren directory or type the full python command.

---

## What Was Set Up

### Method 1: Shell Alias (Active) ✅

Added to your `~/.zshrc` file:
```bash
alias soren='cd /Users/siddhaperformance/Desktop/soren && python3 hello_claude.py'
```

**How it works:**
- When you type `soren`, it automatically:
  1. Changes to the soren directory
  2. Runs the Python script
  3. You interact with Soren normally

**To verify:**
```bash
which soren
# Output: soren: aliased to cd /Users/siddhaperformance/Desktop/soren && python3 hello_claude.py
```

### Method 2: Standalone Launcher (Backup)

Also created: `/Users/siddhaperformance/Desktop/soren/soren`

A standalone executable script you can run directly:
```bash
cd ~/Desktop/soren
./soren
```

Or add it to your PATH for global access.

---

## First Run

### Option A: Reload Your Shell

Close and reopen your terminal, then:
```bash
soren
```

### Option B: Reload Config (Faster)

In your current terminal:
```bash
source ~/.zshrc
soren
```

---

## Examples

### Start Soren from anywhere:
```bash
# You're in any directory
$ pwd
/Users/siddhaperformance/Documents

# Just type 'soren'
$ soren

Execution log: logs/soren_execution_log_2026-02-10_15-30-00.log
Soren is ready. Type 'quit' to exit.

You: _
```

### After quitting:
```bash
You: quit
Goodbye!

# You're back in the soren directory
$ pwd
/Users/siddhaperformance/Desktop/soren
```

---

## Comparison

### Before:
```bash
cd /Users/siddhaperformance/Desktop/soren
python3 hello_claude.py
```

### After:
```bash
soren
```

Much cleaner! 🎉

---

## Customization

### Want to add a welcome message?

Edit `~/.zshrc` and modify the alias:
```bash
alias soren='cd /Users/siddhaperformance/Desktop/soren && echo "Starting Soren..." && python3 hello_claude.py'
```

Then reload:
```bash
source ~/.zshrc
```

### Want a different name?

Edit `~/.zshrc` and change `soren` to whatever you prefer:
```bash
alias ai='cd /Users/siddhaperformance/Desktop/soren && python3 hello_claude.py'
alias s='cd /Users/siddhaperformance/Desktop/soren && python3 hello_claude.py'
alias agent='cd /Users/siddhaperformance/Desktop/soren && python3 hello_claude.py'
```

---

## Troubleshooting

### "soren: command not found"

**Solution 1:** Reload your shell config
```bash
source ~/.zshrc
```

**Solution 2:** Close and reopen your terminal

**Solution 3:** Verify the alias exists
```bash
cat ~/.zshrc | grep soren
```

### Want to remove the alias?

Edit `~/.zshrc` and remove or comment out the soren line:
```bash
# alias soren='cd /Users/siddhaperformance/Desktop/soren && python3 hello_claude.py'
```

Then reload:
```bash
source ~/.zshrc
```

---

## Multiple Terminal Windows

The alias works in **all** terminal windows, but:
- **New windows:** Automatically have the alias (loads from .zshrc)
- **Existing windows:** Need to run `source ~/.zshrc` once

---

## Advanced: Add to System PATH (Optional)

If you want to use the standalone `soren` script instead of the alias:

1. Add the soren directory to your PATH in `~/.zshrc`:
   ```bash
   export PATH="/Users/siddhaperformance/Desktop/soren:$PATH"
   ```

2. Reload:
   ```bash
   source ~/.zshrc
   ```

3. Now `soren` runs the script directly (instead of the alias)

---

## Summary

✅ **Setup:** Complete
✅ **Command:** `soren` (from anywhere)
✅ **Location:** Works in any directory
✅ **Method:** Shell alias in `~/.zshrc`

**To start using it right now:**
```bash
source ~/.zshrc
soren
```

Enjoy! 🚀
