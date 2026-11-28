"""Static context-tax test: what this plugin adds to EVERY request, without calling a model.

Counts skill/agent/command descriptions and the SessionStart text. Tokens are estimated as chars / 4
(English text); the live test (claude -p with and without the plugin) gives the real number.
Fails (exit 1) when the estimate exceeds the budget in tax_budget.json.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHARS_PER_TOKEN = 4


def description(md: Path) -> str:
    m = re.search(r"^description:\s*(.+)$", md.read_text(), re.M)
    return m.group(1).strip() if m else ""


def main() -> int:
    budget = json.loads((ROOT / "tests" / "tax_budget.json").read_text())["max_tokens_estimate"]
    items = [(f"skill {p.parent.name}", description(p)) for p in sorted(ROOT.glob("skills/*/SKILL.md"))
             if not re.search(r"^disable-model-invocation:\s*true", p.read_text(), re.M)]  # user-only skills are not listed
    items += [(f"agent {p.stem}", description(p)) for p in sorted(ROOT.glob("agents/*.md"))]
    items += [(f"command {p.stem}", description(p)) for p in sorted(ROOT.glob("commands/*.md"))]
    items.append(("SessionStart text", (ROOT / "hooks" / "session_rules.md").read_text()))
    total = 0
    for name, text in items:
        tokens = round(len(text) / CHARS_PER_TOKEN)
        total += tokens
        print(f"{name:24} {len(text):6} chars  ~{tokens:5} tokens")
    print(f"{'TOTAL':24} {'':6}        ~{total:5} tokens (budget {budget})")
    return 0 if total <= budget else 1


if __name__ == "__main__":
    sys.exit(main())
