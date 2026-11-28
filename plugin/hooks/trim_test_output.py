#!/usr/bin/env python3
"""PostToolUse hook for Bash: shorten long logs of PASSING test runs.

Safety rules:
- Only test commands (pytest, jest, go test, ...). Everything else passes through untouched.
- Failed runs normally arrive as PostToolUseFailure, which this hook does not handle, so they are never shortened.
  If a run with failure lines still arrives here, every FAIL/ERROR/Traceback line is kept.
- The full log is saved to a file and its path is printed at the top, so nothing is lost.
- All other fields of the tool output (interrupted, returnCodeInterpretation, ...) are preserved.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path

TEST_CMD = re.compile(
    r"\b(pytest|py\.test|python3? -m (pytest|unittest)|vitest|jest|mocha|go test|cargo (test|nextest)"
    r"|(npm|pnpm|yarn|bun) (run )?test|rspec|phpunit|dotnet test|ctest|tox|nox"
    r"|mvn\b[^|;&]* test|\.?/?gradlew?\b[^|;&]* test)\b"
)
SIGNAL = re.compile(r"FAIL|ERROR|error:|Error:|failed|Traceback|panic|Exception|Assertion|✗|✕|WARN", re.I)
MIN_LINES = 120
HEAD = 15
TAIL = 60
MAX_SIGNAL = 150
KEEP_LOGS = 50


def log_dir() -> Path:
    base = os.environ.get("CLAUDE_PLUGIN_DATA") or str(Path.home() / ".claude" / "plugins" / "data" / "perfect-claude-perfect-claude")
    path = Path(base) / "test-logs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def shorten(text: str, log_path: Path) -> str | None:
    lines = text.splitlines()
    if len(lines) <= MIN_LINES:
        return None
    middle = lines[HEAD:-TAIL]
    signal = [line for line in middle if SIGNAL.search(line)][:MAX_SIGNAL]
    omitted = len(middle) - len(signal)
    kept = HEAD + len(signal) + TAIL
    parts = [f"[perfect-claude: passing test log shortened, kept {kept} of {len(lines)} lines. Full log: {log_path}]",
             *lines[:HEAD]]
    if signal:
        parts += ["[... lines matching FAIL/ERROR/WARN from the omitted part:]", *signal]
    parts += [f"[... {omitted} lines omitted ...]", *lines[-TAIL:]]
    return "\n".join(parts)


def prune(directory: Path) -> None:
    logs = sorted(directory.glob("*.log"), key=lambda p: p.stat().st_mtime)
    for old in logs[:-KEEP_LOGS]:
        old.unlink(missing_ok=True)


def process(event: dict) -> dict | None:
    """Return the shortened tool output, or None to leave it untouched."""
    if event.get("tool_name") != "Bash":
        return None
    command = (event.get("tool_input") or {}).get("command", "")
    response = event.get("tool_response")
    if not TEST_CMD.search(command) or not isinstance(response, dict):
        return None
    if response.get("interrupted") or response.get("isImage"):
        return None
    stdout, stderr = response.get("stdout"), response.get("stderr")
    if not isinstance(stdout, str) or not isinstance(stderr, str):
        return None

    directory = log_dir()
    log_path = directory / f"{time.strftime('%Y%m%d-%H%M%S')}-{os.getpid()}.log"
    new_stdout, new_stderr = shorten(stdout, log_path), shorten(stderr, log_path)
    if new_stdout is None and new_stderr is None:
        return None

    log_path.write_text(f"$ {command}\n--- stdout ---\n{stdout}\n--- stderr ---\n{stderr}\n")
    prune(directory)
    return {**response, "stdout": new_stdout or stdout, "stderr": new_stderr or stderr}


def main() -> int:
    updated = process(json.load(sys.stdin))
    if updated is not None:
        json.dump({"hookSpecificOutput": {"hookEventName": "PostToolUse", "updatedToolOutput": updated}}, sys.stdout)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # a broken hook must not break the tool call; exit 1 = non-blocking, shown to the user
        print(f"perfect-claude trim_test_output: {exc}", file=sys.stderr)
        sys.exit(1)
