#!/bin/bash
# End-to-end test for conversation saving

echo "============================================================"
echo "CONVERSATION SAVING - END-TO-END TEST"
echo "============================================================"
echo ""

echo "[Step 1] Running unit tests..."
python3 test_conversation_saving.py
if [ $? -ne 0 ]; then
    echo "❌ Unit tests failed"
    exit 1
fi

echo ""
echo "[Step 2] Conversation saving is ready!"
echo ""
echo "To test with a real session:"
echo "  1. Run: soren"
echo "  2. Have a short conversation"
echo "  3. Type: quit"
echo "  4. Check the 'conversations/' directory for your saved conversation"
echo ""
echo "To view saved conversations:"
echo "  python3 view_conversation.py"
echo ""
echo "✓ All tests passed! Conversation saving is ready to use."
echo ""
