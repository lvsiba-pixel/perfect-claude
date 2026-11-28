"""Batch nudge: after three requests in a row that each made one read-only Bash call,
add one line asking the model to combine reads. Every request re-reads the whole context,
so four single reads cost four context reads where one command would cost one.

Request boundaries come from the transcript (one assistant message id = one request).
Unknown tool ids (a subagent's calls) and user messages in between never trigger it.
"""
from __future__ import annotations

import json
import os
import re

STREAK = 3
COOLDOWN = 6
TAIL_BYTES = (262_144, 2_097_152)
READ_ONLY = set(
    "cat head tail grep egrep fgrep rg ag find fd ls wc awk jq yq stat file tree nl sort cut sed diff "
    "du df which type pwd xxd od strings uniq tr column basename dirname realpath readlink less more".split()
)
SKIP = set("cd echo printf true : set export".split())
TEXT = ("[perfect-claude] Three requests in a row each made one read-only Bash call. Every request re-reads "
        "the whole context: put the next reads in one command (cmd1; cmd2) or in one message.")


def is_read_only(command: str) -> bool:
    if not isinstance(command, str) or not command.strip():
        return False
    if re.search(r"(?<![0-9&])>(?!\s*/dev/null)|<<|\bsed\s+-[a-zA-Z]*i|\$\(|`", command):
        return False
    seen = False
    for segment in re.split(r"&&|\|\||;|\||\n", command):
        words = segment.strip().split()
        if not words or words[0] in SKIP:
            continue
        if os.path.basename(words[0]) not in READ_ONLY:
            return False
        seen = True
    return seen


def read_tail(path: str, size: int) -> list[str]:
    with open(path, "rb") as fh:
        fh.seek(0, os.SEEK_END)
        end = fh.tell()
        fh.seek(max(0, end - size))
        lines = fh.read().decode("utf-8", "replace").split("\n")
    return lines[1:] if end > size else lines


def requests(lines: list[str]) -> list[dict]:
    """Ordered requests: {'id', 'tools': [(tool_use_id, name, command)]}; a user prompt is {'id': None}."""
    out, index = [], {}
    for line in lines:
        if '"assistant"' not in line and '"user"' not in line:
            continue
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if row.get("isSidechain"):
            continue
        message = row.get("message")
        if not isinstance(message, dict):
            continue
        content = message.get("content")
        if row.get("type") == "user":
            is_prompt = isinstance(content, str) or (
                isinstance(content, list) and any(isinstance(b, dict) and b.get("type") == "text" for b in content))
            if is_prompt and not row.get("isMeta"):
                out.append({"id": None, "tools": []})
            continue
        if row.get("type") != "assistant" or not message.get("id"):
            continue
        request = index.get(message["id"])
        if request is None:
            request = index[message["id"]] = {"id": message["id"], "tools": []}
            out.append(request)
        for block in content if isinstance(content, list) else []:
            if isinstance(block, dict) and block.get("type") == "tool_use":
                command = (block.get("input") or {}).get("command", "")
                request["tools"].append((block.get("id"), block.get("name"), command))
    return out


def single_read(request: dict) -> bool:
    tools = request["tools"]
    return request["id"] is not None and len(tools) == 1 and tools[0][1] == "Bash" and is_read_only(tools[0][2])


def check(event: dict, state_dir: str) -> str | None:
    command = (event.get("tool_input") or {}).get("command", "")
    path, tool_id, session = event.get("transcript_path"), event.get("tool_use_id"), event.get("session_id") or "x"
    if not (path and tool_id and is_read_only(command) and os.path.isfile(path)):
        return None
    for size in TAIL_BYTES:
        found = requests(read_tail(path, size))
        position = next((i for i, r in enumerate(found) if any(t[0] == tool_id for t in r["tools"])), None)
        if position is not None and position >= STREAK:
            break
    else:
        return None
    previous = found[position - STREAK:position]
    if not all(single_read(r) for r in previous):
        return None
    state = os.path.join(state_dir, f"nudge-{re.sub(r'[^A-Za-z0-9_-]', '', session)}.json")
    try:
        with open(state, encoding="utf-8") as fh:
            last = json.load(fh).get("last")
    except (OSError, ValueError):
        last = None
    recent = {r["id"] for r in found[max(0, position - COOLDOWN):position + 1]}
    if last in recent:
        return None
    os.makedirs(state_dir, exist_ok=True)
    with open(state, "w", encoding="utf-8") as fh:
        json.dump({"last": found[position]["id"]}, fh)
    return TEXT
