#!/usr/bin/env python3
"""Hook launcher: run hooks/<name>.py from the active install of this plugin.

A running session keeps the install path it started with. When the plugin is updated,
this launcher sends that session's hooks to the new version, so every session switches
without a restart. A copy loaded with --plugin-dir (development) always runs its own code.
"""
from __future__ import annotations

import json
import os
import runpy
import sys

PLUGIN_ID = "perfect-claude@perfect-claude"
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def active_root() -> str:
    config = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")
    cache = os.path.join(config, "plugins", "cache") + os.sep
    if not HERE.startswith(cache):
        return HERE
    try:
        with open(os.path.join(config, "plugins", "installed_plugins.json"), encoding="utf-8") as fh:
            entries = json.load(fh).get("plugins", {}).get(PLUGIN_ID) or []
    except (OSError, ValueError):
        return HERE
    for entry in entries:
        path = entry.get("installPath")
        if entry.get("scope") == "user" and path and os.path.isdir(os.path.join(path, "hooks")):
            return path
    return HERE


def main() -> None:
    name = sys.argv[1]
    root = active_root()
    target = os.path.join(root, "hooks", name + ".py")
    if not os.path.isfile(target):
        root, target = HERE, os.path.join(HERE, "hooks", name + ".py")
    os.environ["CLAUDE_PLUGIN_ROOT"] = root
    sys.path.insert(0, os.path.join(root, "hooks"))
    sys.argv = [target] + sys.argv[2:]
    runpy.run_path(target, run_name="__main__")


if __name__ == "__main__":
    main()
