# Direction Agent

Daily task selector for the Soren 90-day build. One task per morning. No negotiation.

## Usage

```bash
# First run (initializes state)
cd soren/
python3 direction.py

# Every morning after
python3 direction.py

# Check last 7 days
python3 direction.py --history

# Reset state (fresh start)
python3 direction.py --reset
```

## How it works

1. Run it each morning
2. Report yesterday's status: `done` / `partial` / `nothing` / `skip`
3. Enter today's energy (1-10) and available deep work hours (0.5-8)
4. Get exactly ONE task for the day

The agent selects from an 8-phase roadmap (30 tasks total) based on your energy, time, and completion history. It tracks streaks, detects scatter patterns, and escalates intervention when you drift.

## Files

- `direction.py` — The Direction Agent (single file, no dependencies)
- `direction_state.json` — Auto-generated state file (created on first run)

## Requirements

Python 3.8+. No external dependencies.
