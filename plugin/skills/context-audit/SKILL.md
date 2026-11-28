---
name: context-audit
description: What the fixed part of every request is made of (instruction files, memory, skills, agents) and what goes unused.
argument-hint: "[days for 'unused', default 30]"
disable-model-invocation: true
allowed-tools: Bash(python3:*)
---

# Fixed context audit

!`python3 "${CLAUDE_SKILL_DIR}/../../scripts/context_audit.py" $ARGUMENTS`

If the block above is empty or was not run, run that one command with Bash.

Explain it to the user in their language, in at most 8 lines: the largest parts, what each costs on every request, and what they could trim (a long memory index, rules that could get `paths:` frontmatter, skills and agents unused for the whole window). Suggest; do not delete or edit anything. Mention `/context` for the exact split of this session. Do not run other tools.
