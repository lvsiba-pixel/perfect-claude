---
name: report
description: Token and cost report for your recent Claude Code sessions, built from local transcripts.
argument-hint: "[days, default 7]"
disable-model-invocation: true
allowed-tools: Bash(python3:*)
---

# Usage report

!`python3 "${CLAUDE_SKILL_DIR}/../../scripts/usage_report.py" $ARGUMENTS`

If the block above is empty or was not run, run that one command with Bash.

Explain the report to the user in their language, in at most 8 lines: the three largest cost drivers and, for each, one concrete fix:
- context written again after a pause over 1 hour: `/perfect-claude:park` before the break, then a fresh session;
- many requests after Bash: chain related steps in one command, independent calls in one message;
- model switch: change model or effort only between tasks;
- large fixed context: `/perfect-claude:context-audit`.
Dollars are API list prices; on a subscription read the shares. Do not run other tools.
