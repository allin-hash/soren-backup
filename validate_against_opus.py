#!/usr/bin/env python3
"""
Validation Script: Compare Sonnet Gap Analysis vs Actual Opus

This script:
1. Takes our implementation (security features)
2. Asks Opus 4.6: "What would you add/improve?"
3. Compares Opus's suggestions to our Sonnet gap analysis
4. Measures accuracy and identifies what we missed

This validates whether Sonnet can accurately predict Opus thinking.
"""

import os
import json
from datetime import datetime
from dotenv import load_dotenv
import anthropic

load_dotenv()

# Our gap analysis from today (what Sonnet predicted Opus would say)
SONNET_GAP_ANALYSIS = {
    "critical": [
        "Measurement & validation system",
        "Security audit trail (logging blocked attempts)",
        "Concrete success examples with metrics"
    ],
    "high_impact": [
        "Visual documentation (diagrams)",
        "Recovery & rollback mechanisms",
        "Rate limiting & abuse prevention"
    ],
    "medium_impact": [
        "Integration tooling (git hooks, CI/CD)",
        "Shared pattern library",
        "Troubleshooting guide"
    ]
}

def query_opus(prompt):
    """Query actual Opus 4.6 for comparison."""
    client = anthropic.Anthropic()

    print("🔮 Querying Opus 4.6...")

    message = client.messages.create(
        model="claude-opus-4-6",  # Actual Opus
        max_tokens=4096,
        temperature=0,  # Deterministic for comparison
        messages=[{
            "role": "user",
            "content": prompt
        }]
    )

    return message.content[0].text

def analyze_security_implementation():
    """Ask Opus to analyze our security implementation."""

    prompt = """
    I implemented security and robustness features for a Python file operation system.

    Here's what I built:

    1. **SecurityValidator class:**
       - Path traversal protection (blocks ../, /etc/, /var/, etc.)
       - Critical file protection (can't overwrite core files)
       - Dangerous pattern detection (eval, exec, rm -rf, etc.)
       - Content sanitization (null bytes, size limits)
       - Disk space validation (2x safety margin)

    2. **Atomic file operations:**
       - Write to temp file
       - Verify content
       - Atomic rename
       - Cleanup on error

    3. **Type safety:**
       - Type hints throughout
       - Pydantic models for validation
       - Runtime validation

    4. **Comprehensive testing:**
       - 13 tests (all passing)
       - Security validation tests
       - Edge case tests (unicode, large files, special chars)
       - Atomic operation tests
       - Property-based test support

    **As Claude Opus 4.6, what would YOU have added or done differently?**

    Please categorize by priority:
    - Critical (must have for production)
    - High Impact (strongly recommended)
    - Medium Impact (nice to have)
    - Low Impact (future consideration)

    Be specific about what's missing and why it matters.
    """

    return query_opus(prompt)

def analyze_opus_gap_framework():
    """Ask Opus to analyze the Opus-gap framework itself (meta!)."""

    prompt = """
    I created a framework called "Opus-Gap Analysis Loop" for cost optimization:

    **The Framework:**
    1. Build feature with Sonnet 4.5 (cheap)
    2. Ask Sonnet: "What would Opus 4.6 have done differently?"
    3. Sonnet analyzes and lists gaps
    4. Human selects high-impact improvements
    5. Sonnet implements them at Opus quality

    Result: ~80% cost savings while achieving Opus-quality output

    **Hypothesis:** The gap between Sonnet and Opus is initiative/foresight,
    not capability. Once gaps are identified, Sonnet can implement them
    at Opus quality.

    **Documentation created:**
    - Complete methodology (6000+ words)
    - Templates for each feature
    - Progress tracking system
    - Global configuration for automatic behavior

    **As Claude Opus 4.6, what's missing from this framework?**

    What would you add to make it more rigorous, validated, or effective?

    Categorize by priority and be specific.
    """

    return query_opus(prompt)

def compare_analyses(sonnet_gaps, opus_response):
    """Compare Sonnet's gap analysis to Opus's actual response."""

    print("\n" + "=" * 70)
    print("COMPARISON: Sonnet Gap Analysis vs Actual Opus")
    print("=" * 70)

    print("\n📊 SONNET PREDICTED (Our Gap Analysis):")
    print(json.dumps(sonnet_gaps, indent=2))

    print("\n🔮 OPUS ACTUAL RESPONSE:")
    print(opus_response)

    print("\n" + "=" * 70)
    print("ANALYSIS QUESTIONS:")
    print("=" * 70)
    print("1. How much overlap? (Did Sonnet predict what Opus said?)")
    print("2. What did Sonnet miss? (Opus mentioned but we didn't predict)")
    print("3. What did Sonnet over-predict? (We predicted but Opus didn't mention)")
    print("4. Accuracy score? (Rough estimate of prediction accuracy)")
    print("\n")

def save_validation_results(opus_security, opus_framework):
    """Save validation results for future reference."""

    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    filename = f"opus_validation_{timestamp}.json"

    results = {
        "timestamp": datetime.now().isoformat(),
        "sonnet_gap_analysis": SONNET_GAP_ANALYSIS,
        "opus_security_analysis": opus_security,
        "opus_framework_analysis": opus_framework,
        "validation_notes": "Compare overlap between Sonnet predictions and Opus actual"
    }

    with open(filename, "w") as f:
        json.dump(results, f, indent=2)

    print(f"✅ Results saved to: {filename}")
    return filename

def main():
    """Run validation experiment."""

    print("=" * 70)
    print("OPUS VALIDATION EXPERIMENT")
    print("Testing if Sonnet can accurately predict Opus thinking")
    print("=" * 70)

    # Check API key
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("❌ Error: ANTHROPIC_API_KEY not found")
        print("Set it in .env file")
        return

    print("\n[Test 1] Security Implementation Analysis")
    print("Asking Opus 4.6 what it would add to our security features...")
    print("(This will cost ~$0.10-0.15 in API calls)")
    print()

    confirm = input("Proceed? (y/N): ").strip().lower()
    if confirm != 'y':
        print("Cancelled.")
        return

    # Query Opus on security implementation
    opus_security = analyze_security_implementation()

    print("\n[Test 2] Framework Analysis")
    print("Asking Opus 4.6 what's missing from the Opus-gap framework...")
    print()

    # Query Opus on the framework itself (meta!)
    opus_framework = analyze_opus_gap_framework()

    # Compare and analyze
    print("\n" + "=" * 70)
    print("SECURITY IMPLEMENTATION")
    compare_analyses(SONNET_GAP_ANALYSIS, opus_security)

    print("\n" + "=" * 70)
    print("FRAMEWORK ANALYSIS")
    print("=" * 70)
    print(opus_framework)

    # Save results
    print("\n")
    results_file = save_validation_results(opus_security, opus_framework)

    print("\n" + "=" * 70)
    print("VALIDATION COMPLETE")
    print("=" * 70)
    print(f"Results saved: {results_file}")
    print()
    print("Next steps:")
    print("1. Review Opus responses")
    print("2. Calculate overlap/accuracy")
    print("3. Identify what Sonnet missed")
    print("4. Refine gap analysis process")
    print("5. Design Engine 6 with learnings")
    print()

if __name__ == "__main__":
    main()
