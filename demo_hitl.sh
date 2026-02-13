#!/bin/bash
# HITL Confirmation Demo
# This script demonstrates the human-in-the-loop confirmation feature

echo "=========================================="
echo "HITL CONFIRMATION DEMO"
echo "=========================================="
echo ""
echo "This demo shows how Soren asks for permission before file writes."
echo ""
echo "Try these commands:"
echo ""
echo "1. 'Write a haiku to haiku.txt'"
echo "   - You'll see a confirmation dialog"
echo "   - Type 'y' to approve or 'n' to deny"
echo ""
echo "2. 'Create a file called test.txt with some content'"
echo "   - Again, you'll be asked to confirm"
echo ""
echo "3. Try typing 'n' to deny and see how Soren responds"
echo ""
echo "=========================================="
echo "Starting Soren..."
echo "=========================================="
echo ""

./soren
