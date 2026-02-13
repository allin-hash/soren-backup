#!/usr/bin/env python3
"""
Quick test to verify tool chaining works.
Simulates a user request that requires multiple tool calls.
"""

import subprocess
import sys

def run_test():
    print("=" * 60)
    print("TOOL CHAIN TEST")
    print("=" * 60)
    print()
    print("This test will verify that Soren can:")
    print("1. Read a file")
    print("2. Analyze its contents")
    print("3. Write a summary to a new file")
    print()
    print("All in ONE conversation turn (from user's perspective)")
    print()
    print("-" * 60)
    print()
    print("Test command to try:")
    print()
    print('  "Read test_data.txt, write a 2-sentence summary to summary.txt"')
    print()
    print("Expected behavior:")
    print("  [tool call] read_file(filepath='test_data.txt')")
    print("  [tool result] <file contents>")
    print("  [tool call] write_file(filepath='summary.txt', content='...')")
    print("  [tool result] Success: File written to 'summary.txt'")
    print("  Soren: <final response confirming completion>")
    print()
    print("-" * 60)
    print()
    print("Ready to test? Run:")
    print("  python3 hello_claude.py")
    print()
    print("Then paste the test command above.")
    print()
    print("=" * 60)

if __name__ == "__main__":
    run_test()
