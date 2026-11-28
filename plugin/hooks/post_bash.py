#!/usr/bin/env python3
"""PostToolUse hook for Bash: shorten passing test logs and nudge toward batched reads.

One process for both, so a Bash call starts one hook, not two. A broken hook must not break
the tool call: errors go to stderr with exit 1 (non-blocking).
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import nudge  # noqa: E402
import trim_test_output  # noqa: E402


def main() -> int:
    event = json.load(sys.stdin)
    output = {"hookEventName": "PostToolUse"}
    updated = trim_test_output.process(event)
    if updated is not None:
        output["updatedToolOutput"] = updated
    state_dir = os.environ.get("CLAUDE_PLUGIN_DATA") or str(
        Path.home() / ".claude" / "plugins" / "data" / "perfect-claude-perfect-claude")
    note = nudge.check(event, os.path.join(state_dir, "state"))
    if note:
        output["additionalContext"] = note
    if len(output) > 1:
        json.dump({"hookSpecificOutput": output}, sys.stdout)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print(f"perfect-claude post_bash: {exc}", file=sys.stderr)
        sys.exit(1)
