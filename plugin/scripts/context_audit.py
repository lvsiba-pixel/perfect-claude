#!/usr/bin/env python3
"""What the fixed part of every request is made of, and which skills and agents go unused.

  context_audit.py [DAYS]    usage window for "unused", default 30

Sizes are estimates from the files (about 4 characters per token for Latin text, 2 for
Cyrillic and other scripts). /context gives the exact split for the current session.
"""
from __future__ import annotations

import collections
import glob
import json
import os
import re
import sys
import time

CONFIG = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")


def tokens(text: str) -> int:
    ascii_chars = sum(1 for ch in text if ord(ch) < 128)
    return round(ascii_chars / 4 + (len(text) - ascii_chars) / 2)


def read(path: str) -> str:
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError:
        return ""


def description(path: str) -> str:
    head = read(path)[:4000]
    match = re.search(r"^description:\s*(.+?)(?=^\w[\w-]*:|^---)", head, re.M | re.S)
    return " ".join(match.group(1).split()) if match else ""


def instruction_files(cwd: str) -> list[str]:
    found = [os.path.join(CONFIG, "CLAUDE.md")]
    found += sorted(glob.glob(os.path.join(CONFIG, "rules", "**", "*.md"), recursive=True))
    folder = os.path.realpath(cwd)
    while True:
        for name in ("CLAUDE.md", os.path.join(".claude", "CLAUDE.md"), "CLAUDE.local.md"):
            found.append(os.path.join(folder, name))
        parent = os.path.dirname(folder)
        if parent == folder:
            break
        folder = parent
    memory = os.path.join(CONFIG, "projects", re.sub(r"[^A-Za-z0-9]", "-", os.path.realpath(cwd)), "memory", "MEMORY.md")
    return [p for p in dict.fromkeys(found + [memory]) if os.path.isfile(p)]


def used(days: float) -> tuple[collections.Counter, collections.Counter]:
    since = time.time() - days * 86400
    skills, agents = collections.Counter(), collections.Counter()
    for path in glob.glob(os.path.join(CONFIG, "projects", "*", "*.jsonl")):
        if os.path.getmtime(path) < since:
            continue
        with open(path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if '"Skill"' in line or '"Agent"' in line or '"Task"' in line:
                    for m in re.finditer(r'"name":"Skill","input":\{"skill":"([^"]+)"', line):
                        skills[m.group(1).split(":")[-1]] += 1
                    for m in re.finditer(r'"subagent_type":"([^"]+)"', line):
                        agents[m.group(1).split(":")[-1]] += 1
                for m in re.finditer(r"<command-name>/?([\w:.-]+)</command-name>", line):
                    skills[m.group(1).split(":")[-1]] += 1
    return skills, agents


def is_conditional(text: str) -> bool:
    """A rule with `paths:` in its frontmatter loads only when matching files are touched."""
    return text.startswith("---") and re.search(r"^paths:", text.split("\n---", 1)[0], re.M) is not None


def main(days: float) -> None:
    cwd = os.getcwd()
    always, conditional = [], []
    for path in instruction_files(cwd):
        text = read(path)
        (conditional if is_conditional(text) else always).append((tokens(text), path.replace(os.path.expanduser("~"), "~")))
    always.sort(reverse=True)
    print(f"Instruction files loaded at every session start: {len(always)}, about {sum(t for t, _ in always)} tokens:")
    for size, path in always[:10]:
        print(f"  {size:>6}  {path}")
    if conditional:
        print(f"Rules loaded only for matching files (paths: frontmatter): {len(conditional)}, "
              f"about {sum(t for t, _ in conditional)} tokens if all load.")
    skill_files = glob.glob(os.path.join(CONFIG, "skills", "*", "SKILL.md"))
    agent_files = glob.glob(os.path.join(CONFIG, "agents", "*.md"))
    skill_desc = {os.path.basename(os.path.dirname(p)): description(p) for p in skill_files}
    agent_desc = {os.path.splitext(os.path.basename(p))[0]: description(p) for p in agent_files}
    print(f"User skills: {len(skill_desc)}, descriptions about {sum(tokens(d) for d in skill_desc.values())} tokens "
          "(Claude Code shortens the listing to a budget, so the real share can be smaller).")
    print(f"User agents: {len(agent_desc)}, descriptions about {sum(tokens(d) for d in agent_desc.values())} tokens.")
    skills_used, agents_used = used(days)
    idle_skills = sorted((n for n in skill_desc if not skills_used[n]), key=lambda n: -tokens(skill_desc[n]))
    idle_agents = sorted((n for n in agent_desc if not agents_used[n]), key=lambda n: -tokens(agent_desc[n]))
    print(f"Not used in {days:g} days: {len(idle_skills)} of {len(skill_desc)} skills "
          f"(about {sum(tokens(skill_desc[n]) for n in idle_skills)} tokens), "
          f"{len(idle_agents)} of {len(agent_desc)} agents (about {sum(tokens(agent_desc[n]) for n in idle_agents)} tokens).")
    print("  largest idle skills: " + ", ".join(f"{n} ({tokens(skill_desc[n])})" for n in idle_skills[:8]))
    print("  largest idle agents: " + ", ".join(f"{n} ({tokens(agent_desc[n])})" for n in idle_agents[:8]))
    print("Exact split for this session: /context. Plugins' skills and agents are not counted here.")


if __name__ == "__main__":
    try:
        window = float(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].strip() else 30.0
    except ValueError:
        sys.exit(f"usage: context_audit.py [days], got {sys.argv[1]!r}")
    main(window)
