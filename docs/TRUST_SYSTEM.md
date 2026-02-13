# Trust System

## Overview

Soren tracks confidence per tool operation using Exponential Moving Average (EMA). This allows the system to learn which operations are safe to auto-approve based on track record.

## How It Works

### Confidence Score (0.0 to 1.0)

Each tool starts at confidence `0.0` (no trust). After each operation:

**On success:**