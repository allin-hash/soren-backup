#!/usr/bin/env python3
"""
Opus 4.6 Full Rebuild of Soren

This script sends the complete Soren codebase and rebuild request to Opus 4.6
for a comprehensive refactoring with all improvements.

Estimated cost: ~$4.50
Estimated time: 10-15 minutes
"""

import os
import sys
import json
import time
from datetime import datetime
from pathlib import Path
from dotenv import load_dotenv
import anthropic

# Load API key
load_dotenv()

def load_file(filepath):
    """Load file contents."""
    with open(filepath, 'r') as f:
        return f.read()

def estimate_tokens(text_or_length):
    """Rough estimate: 1 token ≈ 4 characters"""
    if isinstance(text_or_length, int):
        return text_or_length // 4
    return len(text_or_length) // 4

def main():
    print("=" * 80)
    print("OPUS 4.6 FULL REBUILD OF SOREN")
    print("=" * 80)
    print()

    # Load files
    print("📄 Loading files...")
    current_code = load_file("hello_claude.py")
    rebuild_request = load_file("OPUS_REBUILD_REQUEST.md")
    system_prompt = load_file("soren_system_prompt_v01.txt")

    # Load validation results (for reference)
    try:
        with open("rigorous_validation_2026-02-11_15-22-31.json", 'r') as f:
            validation_data = json.load(f)
        validation_summary = json.dumps({
            "total_cost": validation_data.get("total_cost"),
            "total_tokens": validation_data.get("total_tokens"),
            "validations_count": len(validation_data.get("validations", []))
        })
    except:
        validation_summary = "Validation results file not fully loaded"

    print(f"  ✓ Current code: {len(current_code):,} chars")
    print(f"  ✓ Rebuild request: {len(rebuild_request):,} chars")
    print(f"  ✓ System prompt: {len(system_prompt):,} chars")
    print()

    # Estimate tokens and cost
    total_input_chars = len(rebuild_request) + len(current_code) + len(system_prompt)
    estimated_input_tokens = estimate_tokens(total_input_chars)
    estimated_output_tokens = 20000  # Expect substantial code output
    estimated_total_tokens = estimated_input_tokens + estimated_output_tokens

    # Opus 4.6 pricing: $15 per 1M input tokens, $75 per 1M output tokens
    estimated_cost = (estimated_input_tokens / 1_000_000 * 15) + (estimated_output_tokens / 1_000_000 * 75)

    print(f"📊 Estimates:")
    print(f"  Input tokens: ~{estimated_input_tokens:,}")
    print(f"  Output tokens: ~{estimated_output_tokens:,} (estimated)")
    print(f"  Total tokens: ~{estimated_total_tokens:,}")
    print(f"  Estimated cost: ${estimated_cost:.2f}")
    print()

    # Confirm (unless --yes flag is provided)
    skip_confirm = "--yes" in sys.argv or "-y" in sys.argv

    if not skip_confirm:
        print("⚠️  This will:")
        print("  1. Send complete Soren codebase to Opus 4.6")
        print("  2. Request full rebuild with all improvements")
        print("  3. Generate refactored code, tests, and documentation")
        print("  4. Cost approximately $3-5")
        print()

        confirmation = input("Proceed with Opus 4.6 rebuild? (yes/no): ").strip().lower()
        if confirmation != "yes":
            print("Cancelled.")
            return
    else:
        print("⚠️  Auto-confirmed with --yes flag")
        print("  - Proceeding with Opus 4.6 rebuild")
        print()

    print()
    print("=" * 80)
    print("🚀 EXECUTING OPUS 4.6 REBUILD")
    print("=" * 80)
    print()

    # Build the prompt
    prompt = f"""# SOREN FULL REBUILD REQUEST

{rebuild_request}

---

## CURRENT CODEBASE

### hello_claude.py
```python
{current_code}
```

---

## CURRENT SYSTEM PROMPT

### soren_system_prompt_v01.txt
```
{system_prompt}
```

---

## YOUR TASK

Based on your rigorous validation (results in rigorous_validation_2026-02-11_15-22-31.json), please provide:

1. **Complete refactored codebase** - All modules with full implementation
2. **Test suite** - Comprehensive tests for all functionality
3. **Documentation** - README, ARCHITECTURE, guides
4. **Migration instructions** - Step-by-step guide to replace current version

**Deliverables:** Working code ready to execute, test, and deploy.

**Quality:** Production-ready, modular, tested, documented.

**Scope:** All improvements from your validation + all deliverables listed above.

Begin with a brief summary of your approach, then provide the complete implementation.
"""

    # Initialize client
    client = anthropic.Anthropic()

    start_time = time.time()

    try:
        print("📡 Calling Opus 4.6 API...")
        print("   (This may take several minutes for a comprehensive rebuild)")
        print()

        # Make API call with streaming
        response_text = ""
        input_tokens = 0
        output_tokens = 0

        with client.messages.stream(
            model="claude-opus-4-6",
            max_tokens=64000,  # Large context for comprehensive output
            temperature=0.2,  # Lower temperature for code generation
            messages=[{
                "role": "user",
                "content": prompt
            }]
        ) as stream:
            print("💬 Receiving response:")
            print("-" * 80)

            for text in stream.text_stream:
                print(text, end="", flush=True)
                response_text += text

            print()
            print("-" * 80)

            # Get final message for token usage
            final_message = stream.get_final_message()
            input_tokens = final_message.usage.input_tokens
            output_tokens = final_message.usage.output_tokens

        elapsed_time = time.time() - start_time

        # Calculate actual cost
        actual_cost = (input_tokens / 1_000_000 * 15) + (output_tokens / 1_000_000 * 75)

        print()
        print("=" * 80)
        print("✅ REBUILD COMPLETE")
        print("=" * 80)
        print()
        print(f"📊 Actual Usage:")
        print(f"  Input tokens: {input_tokens:,}")
        print(f"  Output tokens: {output_tokens:,}")
        print(f"  Total tokens: {input_tokens + output_tokens:,}")
        print(f"  Actual cost: ${actual_cost:.2f}")
        print(f"  Time: {elapsed_time:.1f}s")
        print()

        # Save results
        timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        output_file = f"opus_rebuild_{timestamp}.md"

        with open(output_file, 'w') as f:
            f.write(f"# Opus 4.6 Rebuild of Soren\n\n")
            f.write(f"**Timestamp:** {datetime.now().isoformat()}\n")
            f.write(f"**Cost:** ${actual_cost:.2f}\n")
            f.write(f"**Tokens:** {input_tokens:,} in + {output_tokens:,} out = {input_tokens + output_tokens:,} total\n")
            f.write(f"**Duration:** {elapsed_time:.1f}s\n\n")
            f.write("---\n\n")
            f.write(response_text)

        print(f"💾 Results saved to: {output_file}")
        print()
        print("📝 Next steps:")
        print("  1. Review the refactored code in the output file")
        print("  2. Extract the new modules and test files")
        print("  3. Run the test suite to verify everything works")
        print("  4. Follow the migration guide to replace current version")
        print()

    except anthropic.RateLimitError as e:
        print(f"❌ Rate limit error: {e}")
        print("Please wait a moment and try again.")
    except anthropic.APIError as e:
        print(f"❌ API error: {e}")
    except Exception as e:
        print(f"❌ Unexpected error: {type(e).__name__}: {e}")

if __name__ == "__main__":
    main()
