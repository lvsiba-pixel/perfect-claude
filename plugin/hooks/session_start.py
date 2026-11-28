#!/usr/bin/env python3
"""SessionStart hook: print the static rules; on a fresh start or /clear also list parked tasks.

The rules text is fixed, so it caches. Parked tasks are listed as one line each (title, date,
path); the model reads a note only when the user continues that task.
"""
from __future__ import annotations

import json
import os
import sys

ROOT = os.environ.get("CLAUDE_PLUGIN_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import park  # noqa: E402


def main() -> int:
    try:
        event = json.load(sys.stdin)
    except ValueError:
        event = {}
    with open(os.path.join(ROOT, "hooks", "session_rules.md"), encoding="utf-8") as fh:
        sys.stdout.write(fh.read())
    if event.get("source", "startup") in ("startup", "clear"):
        notes = park.list_notes(event.get("cwd") or os.getcwd())
        if notes:
            print("\nParked tasks in this folder (saved with /perfect-claude:park). Read a note only if the user continues "
                  f"that task, then run: python3 \"{os.path.join(ROOT, 'scripts', 'park.py')}\" done NOTE_PATH")
            for note in notes:
                print(f"- {note['title']} ({note['date']}): {note['path']}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print(f"perfect-claude session_start: {exc}", file=sys.stderr)
        sys.exit(1)
