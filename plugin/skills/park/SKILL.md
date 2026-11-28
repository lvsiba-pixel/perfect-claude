---
name: park
description: Save the current task to a short note so a fresh session (or /clear) continues it without the long context.
argument-hint: "[title]"
disable-model-invocation: true
allowed-tools: Bash(python3:*)
---

# Park the task

Resuming a large context after the prompt cache expires writes all of it again. A short note plus a fresh session costs a fraction of that.

1. Write the note from what you know now, at most 30 lines, no narrative:
   - Goal: one or two lines, in the user's words.
   - Done: what changed, with path:line, and which checks are green.
   - Next: numbered concrete steps.
   - Files and commands: the ones the next step needs.
   - Open: questions, risks, decisions the user still has to make.
2. Save it with one Bash call (title: `$ARGUMENTS`, or a 3-6 word name of the task):

```bash
python3 "${CLAUDE_SKILL_DIR}/../../scripts/park.py" write --title "TITLE" <<'PARK'
NOTE
PARK
```

3. Tell the user in two lines: the task is parked; after /clear or in a new session in this folder it is listed automatically, and "continue TITLE" picks it up.
