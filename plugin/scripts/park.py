#!/usr/bin/env python3
"""Parked tasks: short state notes that let a fresh session continue a task cheaply.

  park.py write --title "..." < note.md   save a note for the current folder, print its path
  park.py list                            list notes for the current folder
  park.py done PATH                       mark a note as continued (it stops being listed)

Notes live in the plugin data folder, one subfolder per working folder, and are listed for
MAX_AGE_DAYS. Nothing is written into the project itself.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import sys
import time
from pathlib import Path

MAX_AGE_DAYS = 14
MAX_LISTED = 5
MAX_CHARS = 6000


def data_dir() -> Path:
    base = os.environ.get("CLAUDE_PLUGIN_DATA")
    if base:
        return Path(base)
    config = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    return config / "plugins" / "data" / "perfect-claude-perfect-claude"


def folder_dir(cwd: str) -> Path:
    real = os.path.realpath(cwd)
    return data_dir() / "park" / hashlib.sha1(real.encode()).hexdigest()[:12]


def write(cwd: str, title: str, text: str) -> Path:
    text = text.strip()
    if not text:
        raise SystemExit("park: empty note, nothing saved")
    title = " ".join(title.split())[:80] or "task"
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:40] or "task"
    directory = folder_dir(cwd)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{time.strftime('%Y%m%d-%H%M%S')}-{slug}.md"
    path.write_text(f"# {title}\nfolder: {os.path.realpath(cwd)}\n\n{text[:MAX_CHARS]}\n", encoding="utf-8")
    return path


def list_notes(cwd: str) -> list[dict]:
    directory = folder_dir(cwd)
    if not directory.is_dir():
        return []
    cutoff = time.time() - MAX_AGE_DAYS * 86400
    notes = []
    for path in sorted(directory.glob("*.md"), key=lambda p: p.stat().st_mtime, reverse=True):
        if path.stat().st_mtime < cutoff:
            continue
        first = path.read_text(encoding="utf-8", errors="replace").split("\n", 1)[0]
        notes.append({"title": first.lstrip("# ").strip() or path.stem,
                      "date": time.strftime("%Y-%m-%d %H:%M", time.localtime(path.stat().st_mtime)),
                      "path": str(path)})
    return notes[:MAX_LISTED]


def done(path: str) -> Path:
    source = Path(path).resolve()
    if source.parent.parent != (data_dir() / "park").resolve() or source.suffix != ".md":
        raise SystemExit(f"park: not a parked note: {path}")
    target = source.with_suffix(".done")
    source.rename(target)
    return target


def main() -> int:
    parser = argparse.ArgumentParser(description="Parked task notes")
    sub = parser.add_subparsers(dest="action", required=True)
    w = sub.add_parser("write")
    w.add_argument("--title", required=True)
    sub.add_parser("list")
    d = sub.add_parser("done")
    d.add_argument("path")
    args = parser.parse_args()
    if args.action == "write":
        print(write(os.getcwd(), args.title, sys.stdin.read()))
    elif args.action == "list":
        for note in list_notes(os.getcwd()):
            print(f"{note['date']}  {note['title']}  {note['path']}")
    else:
        print(done(args.path))
    return 0


if __name__ == "__main__":
    sys.exit(main())
