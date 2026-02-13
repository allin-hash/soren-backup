#!/bin/bash
# Quick test to demonstrate autonomous loop in action

echo "=========================================="
echo "QUICK TEST - Autonomous Agent Loop"
echo "=========================================="
echo ""
echo "This will verify:"
echo "  1. Implementation is correct"
echo "  2. Test files exist"
echo "  3. Show you exactly what to type"
echo ""

# Step 1: Verify implementation
echo "Step 1: Verifying implementation..."
./verify_loop.sh
echo ""

# Step 2: Check test files
echo "Step 2: Checking test files..."
if [ -f "test_data.txt" ]; then
    echo "✅ test_data.txt exists"
else
    echo "❌ test_data.txt missing"
    exit 1
fi

if [ -f "poem.txt" ]; then
    echo "✅ poem.txt exists"
else
    echo "❌ poem.txt missing"
    exit 1
fi

echo ""

# Step 3: Check API key
echo "Step 3: Checking API key..."
if [ -f ".env" ] && grep -q "ANTHROPIC_API_KEY" .env; then
    echo "✅ API key found in .env"
else
    echo "⚠️  Warning: No .env file or API key not found"
    echo "   Create .env with: ANTHROPIC_API_KEY=your-key-here"
fi

echo ""
echo "=========================================="
echo "✅ READY TO TEST"
echo "=========================================="
echo ""
echo "Now run:"
echo "  python3 hello_claude.py"
echo ""
echo "Then type this command:"
echo ""
echo "┌─────────────────────────────────────────┐"
echo "│ Read test_data.txt and write a         │"
echo "│ 2-sentence summary to summary.txt      │"
echo "└─────────────────────────────────────────┘"
echo ""
echo "LOOK FOR:"
echo "  [tool call] read_file(...) [iteration 1/10]"
echo "  [tool call] write_file(...) [iteration 2/10]"
echo "  [iterations] 2/10"
echo ""
echo "After Soren responds, verify the file:"
echo "  cat summary.txt"
echo ""
echo "Then type: quit"
echo ""
echo "=========================================="
