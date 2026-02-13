# Engine 6 — Self-Improvement System

## Overview

Engine 6 is Soren's self-improvement mechanism. Instead of assuming Sonnet's output is correct, it systematically analyzes work for gaps and tracks what it misses over time.

## The 5-Step Process

### Step 1: Complete Implementation
Normal Soren execution. No changes to the standard workflow.

### Step 2: Structured Gap Analysis
Instead of one generic "review your work" prompt, Engine 6 runs **5 specific analysis prompts**:

1. **Error Handling** — What error conditions are unhandled?
2. **Security** — Could the LLM be tricked into dangerous operations?
3. **Assumptions** — What assumptions are fragile or undocumented?
4. **Performance** — Are there unnecessary inefficiencies?
5. **Architecture** — Is the problem framed correctly?

Each prompt is designed to catch a specific category of issues that Sonnet tends to miss.

### Step 3: Human Review
Findings are presented with severity ratings:
