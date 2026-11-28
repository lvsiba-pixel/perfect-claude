# perfect-claude

Token and cost discipline for Claude Code. Version 0.2.0.

Built from a week of real sessions: most of the spend was the whole context re-read on every request, the whole context written again after a break, and many one-step Bash requests. 0.2 targets those.

## What it does

| Component | Effect |
|---|---|
| `SessionStart` rules (static text, ~370 tokens) | fewer requests (chain shell steps, batch calls, no sleep polling), narrow reads through any tool, scout only for large searches, no model switch mid-task, park before a break |
| `perfect-claude:economy` skill | task routing: question / small edit / bug / feature / audit, plus the request and cache rules |
| `perfect-claude:scout` agent (Haiku, read-only) | broad code search outside the main context, returns `path:line` |
| `/perfect-claude:report [days]` | where the money went in your recent sessions, from local transcripts: cache reads and writes, rewrites after pauses, model switches and compactions, what starts requests, subagents |
| `/perfect-claude:context-audit [days]` | what the fixed part of every request is made of and which skills and agents went unused |
| `/perfect-claude:park [title]` | saves the task to a short note; after `/clear` or in a new session in the same folder the note is listed, so you continue without the long context |
| `PostToolUse` hook on Bash | long logs of passing test runs shortened (full log saved to a file); after three one-call read-only Bash requests in a row, one line asks the model to combine reads |
| hook launcher | hooks run from the active install, so a running session switches to a new version without a restart |

The status line meter (cache saving, context, next request price) is a separate plugin in the same marketplace: `perfect-claude-meter`.

Not covered: a model switch cannot be blocked by a hook, only shown in advance (meter) and advised against (rules).

## Install and updates

```bash
claude plugin marketplace add /path/to/perfect-claude
claude plugin install perfect-claude@perfect-claude
claude plugin install perfect-claude-meter@perfect-claude
```

Automatic updates: set `"autoUpdate": true` for the marketplace in `~/.claude/settings.json` (`extraKnownMarketplaces.perfect-claude`). Claude Code then updates the marketplace and its plugins when a session starts; running sessions pick up the new hooks through the launcher, and new skill text on their next start or `/reload-plugins`.

Try without installing: `claude --plugin-dir /path/to/perfect-claude/plugin`.

## Checks

```bash
python3 -m unittest discover -s tests   # hooks, park, launcher, report, price table sync
python3 tests/tax.py                    # static context tax vs budget
claude plugin validate .
```
