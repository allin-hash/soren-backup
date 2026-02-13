#!/bin/bash
#
# demo_halt.sh — Demonstrates Governor Halt Command
#
# This script shows how the halt mechanism works during autonomous execution.
# In a real scenario, Governor would type "halt" while Soren is executing tools.

echo "========================================"
echo "HALT COMMAND DEMONSTRATION"
echo "========================================"
echo ""
echo "The Governor Halt Command allows you to stop autonomous"
echo "tool execution mid-flight by typing 'halt'."
echo ""
echo "How it works:"
echo "1. During autonomous execution, type: halt"
echo "2. Soren checks the halt flag before each tool call"
echo "3. Execution stops cleanly, logs the halt event"
echo "4. Control returns to Governor immediately"
echo ""
echo "Test Coverage:"
echo "✓ Halt during multi-step tool chains (3+ tools)"
echo "✓ Halt between iterations"
echo "✓ Halt before tool execution"
echo "✓ Thread-safe halt flag access"
echo "✓ Halt logging with context"
echo "✓ Halt flag clears on next user input"
echo ""
echo "Running unit tests..."
echo ""

python3 test_halt_command.py

if [ $? -eq 0 ]; then
    echo ""
    echo "========================================"
    echo "✅ ALL TESTS PASSED"
    echo "========================================"
    echo ""
    echo "The halt mechanism is ready for use."
    echo ""
    echo "To test interactively:"
    echo "1. Start Soren: ./soren"
    echo "2. Ask Soren to execute multiple tools"
    echo "3. While execution is running, type: halt"
    echo "4. Observe execution stopping cleanly"
    echo ""
    echo "Example prompt that triggers multi-tool execution:"
    echo '  "List the files in this directory, read README.md, and summarize it"'
    echo ""
else
    echo ""
    echo "❌ TESTS FAILED"
    echo "Check errors above."
    exit 1
fi
