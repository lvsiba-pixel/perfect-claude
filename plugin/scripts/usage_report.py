#!/usr/bin/env python3
"""Where the money goes in your Claude Code sessions. Local and read-only.

  usage_report.py [DAYS]     default 7

Reads the transcripts in ~/.claude/projects (or $CLAUDE_CONFIG_DIR/projects) and prices every
model request with data/prices.json (list prices; a subscription counts limits its own way,
so read the shares, not the dollars).
"""
from __future__ import annotations

import collections
import glob
import json
import os
import re
import statistics
import sys
import time
from datetime import datetime

PLUGIN_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")
HOUR = 3600

with open(os.path.join(PLUGIN_ROOT, "data", "prices.json"), encoding="utf-8") as _fh:
    _TABLE = json.load(_fh)
PRICES, HAIKU_BIG = _TABLE["models"], _TABLE["haiku-5-5-over-100k"]
UNPRICED: set[str] = set()

READ = set("cat head tail grep egrep rg find ls wc awk jq stat file tree nl sort cut sed diff du which pwd xxd strings uniq".split())
SCRIPT = set("python python3 node deno bun ruby php osascript tsx bash sh zsh".split())
BUILD = set("npm npx pnpm yarn vercel supabase vite tsc cargo make docker xcodebuild pip pip3 brew".split())
NET = set("curl wget dig ping nc open lsof ps kill pkill launchctl".split())
WRITE = set("cp mv rm touch chmod tee ln perl unzip zip tar rsync mkdir".split())
SKIP = set("cd export set source . echo printf true time sudo env exec command nohup".split())


def price(model: str, prompt: int) -> list[float]:
    key = max((k for k in PRICES if k in model), key=len, default=None)
    if key is None:
        UNPRICED.add(model)
        return [0, 0, 0, 0, 0]
    return HAIKU_BIG if key == "haiku-5-5" and prompt > 100_000 else PRICES[key]


def bash_kind(command: str) -> str:
    if not isinstance(command, str):
        return "other"
    if re.search(r"(^|[\s;&|(])sleep\s+[0-9]", command):
        return "waiting (sleep)"
    for segment in re.split(r"&&|\|\||;|\n|\|", command):
        words = segment.strip().split()
        while words and (re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", words[0]) or words[0] in SKIP):
            words = words[1:]
        if not words:
            continue
        word = os.path.basename(words[0])
        if (word == "cat" and (">" in segment or "<<" in segment)) or (word == "sed" and re.search(r"\s-[a-zA-Z]*i", segment)):
            return "writing files via shell"
        for kind, names in (("reading and search (cat, grep, sed, ls)", READ), ("scripts (python, node)", SCRIPT),
                            ("build and deploy", BUILD), ("network and processes", NET), ("writing files via shell", WRITE)):
            if word in names:
                return kind
        return "git" if word in ("git", "gh") else "other"
    return "other"


def stamp(value: object) -> float | None:
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def load(path: str, sidechain: bool = False) -> list[dict]:
    rows, order, after_compact = {}, [], False
    with open(path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if '"usage"' not in line and "compact_boundary" not in line:
                continue
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            if entry.get("isSidechain") and not sidechain:
                continue
            if entry.get("type") == "system" and entry.get("subtype") == "compact_boundary":
                after_compact = True
                continue
            message = entry.get("message")
            if entry.get("type") != "assistant" or not isinstance(message, dict):
                continue
            mid, usage, model = message.get("id"), message.get("usage"), message.get("model") or "?"
            if not mid or not isinstance(usage, dict) or model.startswith("<"):
                continue
            row = rows.get(mid)
            if row is None:
                row = rows[mid] = {"id": mid, "model": model, "t": stamp(entry.get("timestamp")), "tools": [],
                                   "bash": [], "skills": [], "agents": [], "post": after_compact, "out": 0}
                after_compact = False
                order.append(mid)
            row["in"] = usage.get("input_tokens") or 0
            row["cw"] = usage.get("cache_creation_input_tokens") or 0
            row["cr"] = usage.get("cache_read_input_tokens") or 0
            row["out"] = max(usage.get("output_tokens") or 0, row["out"])
            row["cw1h"] = (usage.get("cache_creation") or {}).get("ephemeral_1h_input_tokens") or 0
            row["prompt"] = row["in"] + row["cw"] + row["cr"]
            for block in message.get("content") if isinstance(message.get("content"), list) else []:
                if isinstance(block, dict) and block.get("type") == "tool_use":
                    name, args = block.get("name") or "?", block.get("input") or {}
                    row["tools"].append("mcp:" + name.split("__")[1] if name.startswith("mcp__") and name.count("__") >= 2 else name)
                    if name == "Bash":
                        row["bash"].append(bash_kind(args.get("command")))
                    elif name == "Skill":
                        row["skills"].append(str(args.get("skill")))
                    elif name in ("Agent", "Task"):
                        row["agents"].append(str(args.get("subagent_type") or "general-purpose"))
    result = [rows[k] for k in order]
    for row in result:
        p = price(row["model"], row["prompt"])
        row["usd_write"] = ((row["cw"] - row["cw1h"]) * p[1] + row["cw1h"] * p[2]) / 1e6
        row["usd_read"] = row["cr"] * p[3] / 1e6
        row["usd_out"] = row["out"] * p[4] / 1e6
        row["usd"] = row["in"] * p[0] / 1e6 + row["usd_write"] + row["usd_read"] + row["usd_out"]
    return result


def trigger(tools: list[str]) -> str:
    if not tools:
        return "user message"
    return tools[0] if len(set(tools)) == 1 else "several tools in one request"


def report(days: float) -> None:
    now = time.time()
    since = now - days * 86400
    files = [f for f in glob.glob(os.path.join(CONFIG, "projects", "*", "*.jsonl")) if now - os.path.getmtime(f) < days * 86400]
    seen, rows_in_window, session_cost, minimums = set(), [], [], []
    rewrite = collections.Counter()
    rewrite_n = collections.Counter()
    rewrite_tok = collections.Counter()
    cause, cause_n, bash, bash_n = (collections.Counter() for _ in range(4))
    chain = collections.Counter()
    for path in files:
        rows = load(path)
        if len(rows) >= 20:
            minimums.append(min(r["prompt"] for r in rows))
        cost = 0.0
        for i, row in enumerate(rows):
            if row["id"] in seen or not (row["t"] and row["t"] >= since):
                continue
            seen.add(row["id"])
            prev = rows[i - 1] if i else None
            rows_in_window.append(row)
            cost += row["usd"]
            kind, tokens, part = None, 0, 0.0
            if prev is None:
                kind, tokens, part = "session start", row["cw"], row["usd_write"]
            elif row["post"]:
                kind, tokens, part = "after compaction", row["cw"], row["usd_write"]
            else:
                excess = row["cw"] - max(row["prompt"] - prev["prompt"], 0)
                if excess > 10_000 and row["cw"]:
                    gap = row["t"] - prev["t"] if prev["t"] else 0
                    kind = ("model switch" if prev["model"] != row["model"] else "pause over 1 hour" if gap > HOUR
                            else "pause 5-60 minutes" if gap > 300 else "rewrite without a pause")
                    tokens, part = excess, row["usd_write"] * excess / row["cw"]
            if kind:
                rewrite[kind] += part
                rewrite_n[kind] += 1
                rewrite_tok[kind] += tokens
            c = trigger(prev["tools"] if prev else [])
            cause[c] += row["usd"]
            cause_n[c] += 1
            if prev and prev["tools"] and set(prev["tools"]) == {"Bash"}:
                b = prev["bash"][0] if len(set(prev["bash"])) == 1 else "several commands in one request"
                bash[b] += row["usd"]
                bash_n[b] += 1
                if row["tools"] and set(row["tools"]) == {"Bash"}:
                    chain["n"] += 1
                    chain["usd"] += row["usd"]
        session_cost.append(cost)

    total = sum(r["usd"] for r in rows_in_window) or 1.0
    n = max(len(rows_in_window), 1)
    pct = lambda x: f"{x / total:.0%}"  # noqa: E731
    write = sum(r["usd_write"] for r in rows_in_window)
    rewritten = sum(v for k, v in rewrite.items())
    print(f"Window: {days:g} days, {sum(1 for c in session_cost if c > 0)} sessions, {len(rows_in_window)} model requests.")
    print(f"Cost at API list prices: ${total:,.0f} (${total / days:,.0f} a day); average request ${total / n:.2f}, "
          f"average context {sum(r['prompt'] for r in rows_in_window) / n / 1000:.0f}k tokens.")
    print(f"Split: cache reads {pct(sum(r['usd_read'] for r in rows_in_window))}, cache writes {pct(write)}, "
          f"output {pct(sum(r['usd_out'] for r in rows_in_window))}.")
    print(f"Cache writes: new content {pct(write - rewritten)}; the context written again:")
    for kind, usd in rewrite.most_common():
        print(f"  {kind}: {pct(usd)}, {rewrite_n[kind]} times, {rewrite_tok[kind] / rewrite_n[kind] / 1000:.0f}k tokens each")
    print("What starts a request (each request re-reads the whole context):")
    for kind, usd in cause.most_common(7):
        print(f"  {kind}: {pct(usd)}, {cause_n[kind]} requests")
    if bash:
        print("  after Bash, by command: " + "; ".join(f"{k} {pct(v)}" for k, v in bash.most_common(5)))
        print(f"  Bash right after Bash: {chain['n']} requests, {pct(chain['usd'])} (upper bound for merging steps)")
    if minimums:
        static = statistics.median(minimums)
        static_usd = sum(min(static, r["cr"]) * price(r["model"], r["prompt"])[3] / 1e6 for r in rows_in_window)
        print(f"Fixed part of the context (median session minimum): {static / 1000:.0f}k tokens, re-read cost {pct(static_usd)}. "
              "See /perfect-claude:context-audit.")
    models = collections.Counter()
    for r in rows_in_window:
        models[r["model"].replace("claude-", "")] += r["usd"]
    print("Models: " + ", ".join(f"{m} {pct(v)}" for m, v in models.most_common(4)))
    skills = collections.Counter(s for r in rows_in_window for s in r["skills"])
    agents = collections.Counter(a for r in rows_in_window for a in r["agents"])
    print(f"perfect-claude use: economy skill {skills['perfect-claude:economy']}, scout agent {agents['perfect-claude:scout']}; "
          f"all subagent calls {sum(agents.values())}.")
    sub_runs, sub_usd, sub_start = 0, 0.0, []
    for path in glob.glob(os.path.join(CONFIG, "projects", "*", "*", "subagents", "*.jsonl")):
        if now - os.path.getmtime(path) > days * 86400:
            continue
        rows = [r for r in load(path, sidechain=True) if r["t"] and r["t"] >= since]
        if rows:
            sub_runs += 1
            sub_usd += sum(r["usd"] for r in rows)
            sub_start.append(rows[0]["prompt"])
    if sub_runs:
        print(f"Subagents: {sub_runs} runs, ${sub_usd:,.0f} on top, ${sub_usd / sub_runs:.2f} a run, "
              f"starting context {statistics.median(sub_start) / 1000:.0f}k.")
    session_cost.sort(reverse=True)
    print(f"Top 3 sessions: {pct(sum(session_cost[:3]))} of the cost.")
    if UNPRICED:
        print("No price in data/prices.json (counted as $0): " + ", ".join(sorted(UNPRICED)))


if __name__ == "__main__":
    try:
        window = float(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].strip() else 7.0
    except ValueError:
        sys.exit(f"usage: usage_report.py [days], got {sys.argv[1]!r}")
    report(window)
