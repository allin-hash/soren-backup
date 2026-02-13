#!/bin/bash
# Demo script for task execution system
# This demonstrates task execution without needing interactive input

echo "=== Task Execution System Demo ==="
echo ""
echo "This script demonstrates the task execution system's core components:"
echo ""
echo "1. Running the comprehensive test suite (25 tests)"
echo "   - Task model serialization"
echo "   - Plan generation"
echo "   - Step execution with verification"
echo "   - Retry logic"
echo "   - Halt integration"
echo "   - Trust system integration"
echo "   - Task persistence"
echo "   - File loading with path validation"
echo ""

python3 -m pytest tests/test_tasks.py -v --tb=short

TEST_EXIT=$?

echo ""
echo "=== Test Results ==="
if [ $TEST_EXIT -eq 0 ]; then
    echo "✅ All tests passed!"
    echo ""
    echo "Task execution system is ready."
    echo ""
    echo "To test interactively:"
    echo '  1. Run: python3 soren_core.py'
    echo '  2. Type: task Create a file called hello.txt containing "Hello from Soren"'
    echo '  3. Or type: task file tasks/test_task.md'
    echo ""
    echo "Governor can type 'halt' during execution to stop between steps."
else
    echo "❌ Some tests failed. Review output above."
    exit 1
fi
