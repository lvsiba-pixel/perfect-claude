#!/bin/bash
# Release a new plugin version: bump, run all checks, install it for this user.
# Running sessions switch on their next hook call (launcher); new sessions load it at start.
# Usage: ./release.sh 0.2.1        (CLAUDE_BIN=... to pick a Claude Code binary)
set -euo pipefail
cd "$(dirname "$0")"
version="${1:?usage: ./release.sh X.Y.Z}"
claude_bin="${CLAUDE_BIN:-claude}"

python3 - "$version" <<'PY'
import json, re, sys
version = sys.argv[1]
if not re.fullmatch(r"\d+\.\d+\.\d+", version):
    sys.exit(f"bad version: {version}")
path = "plugin/.claude-plugin/plugin.json"
data = json.load(open(path))
data["version"] = version
open(path, "w").write(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
print(f"plugin.json -> {version}")
PY

(cd plugin && python3 -m unittest discover -s tests -q && python3 tests/tax.py > /dev/null)
"$claude_bin" plugin validate plugin > /dev/null
"$claude_bin" plugin marketplace update perfect-claude
"$claude_bin" plugin update perfect-claude@perfect-claude
"$claude_bin" plugin update perfect-claude-meter@perfect-claude
echo "released $version"
