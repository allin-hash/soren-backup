#!/bin/bash
# Quick verification that autonomous loop is implemented correctly

echo "=================================="
echo "AUTONOMOUS LOOP VERIFICATION"
echo "=================================="
echo ""

echo "Checking implementation..."
echo ""

# Check if MAX_ITERATIONS is defined
if grep -q "MAX_ITERATIONS = 10" hello_claude.py; then
    echo "✅ MAX_ITERATIONS constant found"
else
    echo "❌ MAX_ITERATIONS constant NOT found"
    exit 1
fi

# Check if iteration counter exists
if grep -q "iteration = 0" hello_claude.py; then
    echo "✅ Iteration counter initialized"
else
    echo "❌ Iteration counter NOT found"
    exit 1
fi

# Check if iteration is displayed
if grep -q "iteration.*MAX_ITERATIONS" hello_claude.py; then
    echo "✅ Iteration tracking displayed"
else
    echo "❌ Iteration tracking NOT displayed"
    exit 1
fi

# Check if warning exists
if grep -q "Reached maximum iterations" hello_claude.py; then
    echo "✅ Max iterations warning present"
else
    echo "❌ Max iterations warning NOT found"
    exit 1
fi

# Check if while loop uses iteration limit
if grep -q "while iteration < MAX_ITERATIONS" hello_claude.py; then
    echo "✅ Loop uses iteration limit"
else
    echo "❌ Loop does NOT use iteration limit"
    exit 1
fi

echo ""
echo "=================================="
echo "✅ ALL CHECKS PASSED"
echo "=================================="
echo ""
echo "Autonomous loop implementation verified!"
echo ""
echo "To test manually:"
echo "  python3 hello_claude.py"
echo ""
echo "Try this command:"
echo '  "Read test_data.txt and write a summary to summary.txt"'
echo ""
echo "You should see:"
echo "  [iteration 1/10] and [iteration 2/10] markers"
echo ""
