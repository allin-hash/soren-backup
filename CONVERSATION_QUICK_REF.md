# 📝 Conversation Saving - Quick Reference

## TL;DR
**Every Soren session is now automatically saved to JSON when you quit.**

## Usage

### Start & Quit Soren
```bash
$ soren
You: [your conversation]
You: quit
📝 Conversation saved to: conversations/conversation_2026-02-11_14-30-45.json
Goodbye!
```

### View Saved Conversations
```bash
# List all
python3 view_conversation.py

# View details
python3 view_conversation.py conversation_2026-02-11_14-30-45.json
```

### Run Tests
```bash
./test_conversation_e2e.sh
```

## What's Saved
- ✅ Every message (yours and Soren's)
- ✅ All tool calls and results
- ✅ Session metadata (tokens, duration, stats)
- ✅ Timestamp

## Storage
**~100 KB per session** (negligible)

## Files
- **Conversations**: `conversations/conversation_*.json`
- **Documentation**: `CONVERSATION_SAVING.md`
- **Tests**: `test_conversation_saving.py`
- **Viewer**: `view_conversation.py`

## Why This Matters
1. **Memory** - Review past conversations
2. **Debugging** - See what went wrong
3. **Continuity** - Build on previous work
4. **Foundation** - Enables future memory features

---
**Status**: ✅ Ready to use
**Tests**: ✅ All passing
**Impact**: 💾 Negligible storage
