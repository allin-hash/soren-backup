#!/bin/bash
# Helper script to view Soren execution logs

set -e

LOG_DIR="logs"

if [ ! -d "$LOG_DIR" ]; then
    echo "No logs directory found yet."
    echo "Run python3 hello_claude.py to generate logs."
    exit 1
fi

# Count log files
LOG_COUNT=$(ls -1 "$LOG_DIR"/soren_execution_log_*.log 2>/dev/null | wc -l | tr -d ' ')

if [ "$LOG_COUNT" -eq 0 ]; then
    echo "No log files found in $LOG_DIR/"
    echo "Run python3 hello_claude.py to generate logs."
    exit 1
fi

echo "Found $LOG_COUNT log file(s)"
echo

# List all logs
echo "Available logs:"
echo "----------------------------------------"
ls -1t "$LOG_DIR"/soren_execution_log_*.log | nl
echo

# Get user choice or show latest
if [ "$1" == "--latest" ] || [ "$1" == "-l" ]; then
    LATEST=$(ls -1t "$LOG_DIR"/soren_execution_log_*.log | head -1)
    echo "Showing latest log: $LATEST"
    echo "========================================"
    cat "$LATEST"
elif [ "$1" == "--all" ] || [ "$1" == "-a" ]; then
    echo "Showing all logs:"
    echo "========================================"
    for log in $(ls -1t "$LOG_DIR"/soren_execution_log_*.log); do
        echo
        echo "=== $log ==="
        cat "$log"
        echo
    done
elif [ -n "$1" ]; then
    # User specified a number
    SELECTED=$(ls -1t "$LOG_DIR"/soren_execution_log_*.log | sed -n "${1}p")
    if [ -n "$SELECTED" ]; then
        echo "Showing log #$1: $SELECTED"
        echo "========================================"
        cat "$SELECTED"
    else
        echo "Invalid log number: $1"
        exit 1
    fi
else
    # Interactive selection
    LATEST=$(ls -1t "$LOG_DIR"/soren_execution_log_*.log | head -1)
    echo "Showing latest log: $LATEST"
    echo "========================================"
    cat "$LATEST"
    echo
    echo
    echo "Usage:"
    echo "  ./view_logs.sh          # View latest log"
    echo "  ./view_logs.sh -l       # View latest log"
    echo "  ./view_logs.sh -a       # View all logs"
    echo "  ./view_logs.sh N        # View log number N"
fi
