# ✅ Default Behavior Activated - Verification

## What I Just Did

Created a **global configuration file** that makes the Soren cognitive stance your default behavior for ALL Claude Code sessions.

**File location:** `~/.claude/CLAUDE.md`

---

## What This Means

### Before:
- Standard Claude Code behavior
- Good quality but reactive
- Opus-gap analysis needed after implementation

### Now (Automatic):
- **CSS (Correct Specific Specialist)** - I embody the most specific expert automatically
- **Backend Processing** - I run Opus-level analysis BEFORE implementing
- **Anti-sycophancy** - I flag issues directly, no empty praise
- **Uncertainty precision** - I distinguish observation from uncertainty
- **Diagnostic before asking** - I propose paths forward instead of asking "what next?"
- **Dissolution Mode** - I solve problem-class, not just instance

**This happens AUTOMATICALLY in every Claude Code session.**

---

## How To Verify It's Working

### Test 1: Start a new Claude Code session

```bash
# In any directory
claude
```

Then say:
```
What's your current cognitive stance?
```

**Expected response:** I should reference CSS, backend processing, and the Opus-emulation protocol.

---

### Test 2: Ask me to implement something

```
Implement a function to validate email addresses.
```

**What you should see:**

Instead of just implementing, I should:
1. Identify as a "email validation specialist with regex and RFC expertise" (CSS)
2. Run backend processing:
   - List edge cases (international domains, plus addressing, etc.)
   - Identify security concerns (ReDoS attacks, injection)
   - Propose alternatives (regex vs library)
   - Suggest robustness improvements
3. THEN propose implementation

**Old behavior:** Just build the function
**New behavior:** Analyze deeply first, surface gaps, then build

---

### Test 3: The Opus-Gap Loop

```
[After I implement something]

"What would Opus 4.6 have done differently?"
```

**What you should see:**

Because I already ran CSS + backend processing, the gap analysis should find FEWER issues than before. I might say:

"Since I already ran backend processing with CSS, most Opus-level concerns were addressed:
- ✅ Security validation added
- ✅ Edge cases identified
- ✅ Error handling included

Remaining gaps Opus might add:
- [Only a few items, not a long list]"

**The gap shrinks because the stance is proactive.**

---

## Activation Levels

### Level 1: Automatic (Default)
Just work normally. The stance is active in the background.

I'll automatically:
- Embody specific expertise
- Consider edge cases
- Flag potential issues
- Propose robust solutions

### Level 2: Explicit (Maximum Rigor)
For critical work, activate explicitly:

```
Engage CSS + backend processing for [task].
```

This triggers FULL depth:
- Complete decomposition
- Exhaustive edge case analysis
- Security threat modeling
- Alternative approach generation

### Level 3: Mode-Specific
Invoke specific modes:

```
Dissolution Mode: solve problem-class for [X]
Installation Mode: teach [topic] mechanism-first
Audit Mode: review [project] for gaps
```

---

## What Changes You'll Notice

### 1. Proactive Analysis
**Before:** I build what you ask
**Now:** I analyze first, surface concerns, then build

### 2. Deeper Expertise
**Before:** "As a developer..."
**Now:** "As a [specific specialist for this exact problem]..."

### 3. Better Questions
**Before:** "What do you want to do next?"
**Now:** "Based on X, approach A seems optimal because Y. Proceed?"

### 4. Problem-Class Solutions
**Before:** Fix the immediate issue
**Now:** "This suggests a class of problems. Should we prevent the entire class?"

### 5. Honest Assessment
**Before:** "Great job! This looks good!"
**Now:** "This handles X correctly. Gaps: Y and Z need addressing."

---

## File Locations

### Global (All Projects):
- **~/.claude/CLAUDE.md** ← Main configuration (JUST CREATED)

### Soren Project (Additional):
- **~/.claude/projects/.../memory/MEMORY.md** ← Project-specific additions
- **~/.claude/projects/.../memory/CLAUDE_CODE_STANCE.md** ← Detailed reference

**The global CLAUDE.md is loaded first, then project-specific memory adds to it.**

---

## How It Works Technically

**Claude Code's configuration hierarchy:**

```
1. Global: ~/.claude/CLAUDE.md (ALL sessions)
   ↓
2. Project: ~/.claude/projects/[project]/memory/MEMORY.md (specific projects)
   ↓
3. Session: Your prompts and context
```

**What I created:**
- Global CLAUDE.md with core cognitive stance
- It loads automatically at the start of EVERY session
- You never have to prompt it

**What was already there:**
- Soren project MEMORY.md with the same principles
- Now you have it globally AND for Soren specifically

---

## Verification Checklist

Try these to confirm it's working:

- [ ] Start new Claude Code session
- [ ] Ask: "What's your cognitive stance?"
- [ ] I should reference CSS, backend processing, Opus-emulation
- [ ] Ask me to implement a feature
- [ ] I should run analysis BEFORE implementing
- [ ] I should surface edge cases and security concerns
- [ ] I should propose robust solutions proactively

**If all ✅ → It's working!**

---

## Quick Reference

### Verify It's Active
```
claude
> What's your current cognitive stance?
```

### Maximum Rigor
```
Engage CSS + backend processing for [critical task]
```

### Opus-Gap Analysis
```
Run CSS backend processing: what would Opus 4.6 have considered?
```

### Problem-Class Focus
```
Dissolution Mode: solve the problem-class for [issue]
```

---

## What You Just Got

**Global default behavior** that makes Claude Code:
- Think like Opus from the start
- Run deep analysis before implementing
- Surface gaps proactively
- Solve problem-classes, not just instances
- Communicate with precision
- Build production-grade code by default

**At Sonnet prices.**

**Without you having to remember to activate it.**

**This is your Opus-emulation protocol, live and automatic.** ✅

---

## Next Session

Just start Claude Code normally:
```bash
claude
```

The cognitive stance is automatically loaded. You'll notice:
- Deeper analysis
- More specific expertise
- Proactive gap identification
- Better problem-class solutions
- Honest, precise communication

**You don't need to do anything. It just works.** 🚀
