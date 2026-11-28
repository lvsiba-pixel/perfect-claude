"""Tests for the 0.2 parts: batch nudge, parked tasks, hook launcher, usage report, price table sync.
Run: python3 -m unittest discover -s tests
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "hooks"))
sys.path.insert(0, str(ROOT / "scripts"))

import nudge  # noqa: E402


def assistant(mid: str, tools: list[tuple[str, str, str]]) -> dict:
    blocks = [{"type": "tool_use", "id": tid, "name": name, "input": {"command": cmd}} for tid, name, cmd in tools]
    return {"type": "assistant", "message": {"id": mid, "content": blocks}}


def tool_result(tid: str) -> dict:
    return {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": tid, "content": "x"}]}}


def write_transcript(path: Path, rows: list[dict]) -> None:
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n")


class NudgeTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.transcript = self.tmp / "t.jsonl"

    def event(self, tid: str, cmd: str = "cat a.py") -> dict:
        return {"transcript_path": str(self.transcript), "tool_use_id": tid, "session_id": "s1",
                "tool_input": {"command": cmd}}

    def singles(self, n: int) -> list[dict]:
        rows = []
        for i in range(n):
            rows += [assistant(f"m{i}", [(f"t{i}", "Bash", f"sed -n '1,9p' f{i}.py")]), tool_result(f"t{i}")]
        return rows

    def test_read_only_classifier(self) -> None:
        for cmd in ("cat a", "grep -n x a b | head", "cd src && ls -la", "sed -n '1,5p' f", "rg foo 2>/dev/null"):
            self.assertTrue(nudge.is_read_only(cmd), cmd)
        for cmd in ("python3 x.py", "cat > f <<EOF", "sed -i s/a/b/ f", "echo x > f", "npm test", "cat $(ls)", ""):
            self.assertFalse(nudge.is_read_only(cmd), cmd)

    def test_fourth_single_read_gets_one_nudge(self) -> None:
        write_transcript(self.transcript, self.singles(4))
        self.assertIsNotNone(nudge.check(self.event("t3"), str(self.tmp / "state")))
        write_transcript(self.transcript, self.singles(5))
        self.assertIsNone(nudge.check(self.event("t4"), str(self.tmp / "state")), "cooldown")

    def test_batched_or_interrupted_runs_are_left_alone(self) -> None:
        rows = self.singles(2) + [assistant("mb", [("ta", "Bash", "cat a"), ("tb", "Bash", "cat b")])]
        rows += self.singles(4)[-2:]
        write_transcript(self.transcript, rows)
        self.assertIsNone(nudge.check(self.event("t3"), str(self.tmp / "state")))
        rows = self.singles(3)[:4] + [{"type": "user", "message": {"content": "next question"}}] + self.singles(4)[4:]
        write_transcript(self.transcript, rows)
        self.assertIsNone(nudge.check(self.event("t3"), str(self.tmp / "state2")))

    def test_unknown_tool_id_and_write_commands(self) -> None:
        write_transcript(self.transcript, self.singles(4))
        self.assertIsNone(nudge.check(self.event("nope"), str(self.tmp / "state")))
        self.assertIsNone(nudge.check(self.event("t3", "rm -r build"), str(self.tmp / "state")))


class ParkTest(unittest.TestCase):
    def setUp(self) -> None:
        self.data = tempfile.mkdtemp()
        self.cwd = tempfile.mkdtemp()
        self.env = {**os.environ, "CLAUDE_PLUGIN_DATA": self.data, "CLAUDE_PLUGIN_ROOT": str(ROOT)}

    def run_py(self, args: list[str], stdin: str = "") -> str:
        out = subprocess.run([sys.executable, *args], input=stdin, capture_output=True, text=True, cwd=self.cwd, env=self.env)
        self.assertEqual(out.returncode, 0, out.stderr)
        return out.stdout

    def session_start(self, source: str) -> str:
        return self.run_py([str(ROOT / "hooks" / "session_start.py")], json.dumps({"source": source, "cwd": self.cwd}))

    def test_write_list_done_and_session_start(self) -> None:
        path = self.run_py([str(ROOT / "scripts" / "park.py"), "write", "--title", "Fix VAT rounding"], "Goal: x\nNext: 1. y").strip()
        self.assertTrue(Path(path).is_file())
        self.assertIn("Fix VAT rounding", self.run_py([str(ROOT / "scripts" / "park.py"), "list"]))
        started = self.session_start("startup")
        self.assertIn("PERFECT CLAUDE economy rules", started)
        self.assertIn(path, started)
        self.assertNotIn(path, self.session_start("resume"))
        self.run_py([str(ROOT / "scripts" / "park.py"), "done", path])
        self.assertNotIn("Parked tasks", self.session_start("clear"))

    def test_done_refuses_other_files(self) -> None:
        out = subprocess.run([sys.executable, str(ROOT / "scripts" / "park.py"), "done", __file__],
                             capture_output=True, text=True, cwd=self.cwd, env=self.env)
        self.assertNotEqual(out.returncode, 0)


class LauncherTest(unittest.TestCase):
    def test_installed_copy_runs_the_active_version(self) -> None:
        config = Path(tempfile.mkdtemp())
        old, new = (config / "plugins" / "cache" / "perfect-claude" / "perfect-claude" / v for v in ("0.1.9", "0.2.0"))
        for root, word in ((old, "old"), (new, "new")):
            (root / "hooks").mkdir(parents=True)
            (root / "hooks" / "run.py").write_text((ROOT / "hooks" / "run.py").read_text())
            (root / "hooks" / "hello.py").write_text(f"import os; print('{word}', os.environ['CLAUDE_PLUGIN_ROOT'])")
        (config / "plugins" / "installed_plugins.json").write_text(json.dumps(
            {"version": 2, "plugins": {"perfect-claude@perfect-claude": [{"scope": "user", "installPath": str(new)}]}}))
        env = {**os.environ, "CLAUDE_CONFIG_DIR": str(config)}
        out = subprocess.run([sys.executable, str(old / "hooks" / "run.py"), "hello"], capture_output=True, text=True, env=env)
        self.assertEqual(out.stdout.strip(), f"new {new}", out.stderr)

    def test_dev_copy_runs_its_own_code(self) -> None:
        env = {**os.environ, "CLAUDE_CONFIG_DIR": tempfile.mkdtemp()}
        out = subprocess.run([sys.executable, str(ROOT / "hooks" / "run.py"), "session_start"], input="{}",
                             capture_output=True, text=True, env=env)
        self.assertIn("PERFECT CLAUDE economy rules", out.stdout, out.stderr)


class ReportTest(unittest.TestCase):
    def test_prices_and_pause_rewrite(self) -> None:
        config = Path(tempfile.mkdtemp())
        project = config / "projects" / "-tmp-x"
        project.mkdir(parents=True)
        now = time.time()
        stamp = lambda t: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))  # noqa: E731
        usage = lambda cw, cr: {"input_tokens": 0, "cache_creation_input_tokens": cw, "cache_read_input_tokens": cr,  # noqa: E731
                                "output_tokens": 1000, "cache_creation": {"ephemeral_1h_input_tokens": cw}}
        rows = [{"type": "assistant", "timestamp": stamp(now - 7200 - 60 * i), "message": {
            "id": f"m{i}", "model": "claude-opus-5-5", "usage": usage(1000, 100_000), "content": []}} for i in range(20, 0, -1)]
        rows.append({"type": "assistant", "timestamp": stamp(now - 60), "message": {
            "id": "back", "model": "claude-opus-5-5", "usage": usage(101_000, 0), "content": []}})
        (project / "s.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
        out = subprocess.run([sys.executable, str(ROOT / "scripts" / "usage_report.py"), "1"], capture_output=True,
                             text=True, env={**os.environ, "CLAUDE_CONFIG_DIR": str(config)})
        self.assertEqual(out.returncode, 0, out.stderr)
        # 20 warm requests: 1k write at $8 + 100k read at $0.2 + 1k out at $20 = $0.048 each; return: 101k at $8 + out = $0.828
        self.assertIn("Cost at API list prices: $2 ", out.stdout)
        self.assertRegex(out.stdout, r"pause over 1 hour: \d+%, 1 times, 101k tokens each")


class PriceSyncTest(unittest.TestCase):
    def test_meter_table_matches_prices_json(self) -> None:
        prices = json.loads((ROOT / "data" / "prices.json").read_text())["models"]
        meter = (ROOT.parent / "meter" / "hooks" / "meter.ts").read_text()
        table = {k: [float(x) for x in v.split(",")] for k, v in re.findall(r"'([a-z0-9-]+)': \[([0-9., ]+)\]", meter)}
        self.assertEqual(set(table), set(prices))
        for key, row in prices.items():
            self.assertEqual(table[key], [float(x) for x in row], key)


if __name__ == "__main__":
    unittest.main()


SYSTEM_PYTHON = "/usr/bin/python3"


@unittest.skipUnless(os.path.exists(SYSTEM_PYTHON), "no system python")
class SystemPythonTest(unittest.TestCase):
    """Hooks may run with the macOS system Python (3.9): every hook must start there."""

    def test_hooks_run_on_system_python(self) -> None:
        env = {"PATH": "/usr/bin:/bin", "HOME": tempfile.mkdtemp(), "CLAUDE_PLUGIN_DATA": tempfile.mkdtemp()}
        log = "\n".join(f"test_{i} ok" for i in range(200))
        cases = [("session_start", {"source": "startup", "cwd": tempfile.mkdtemp()}, "PERFECT CLAUDE"),
                 ("post_bash", {"tool_name": "Bash", "tool_input": {"command": "pytest"},
                                "tool_response": {"stdout": log, "stderr": ""}}, "passing test log shortened")]
        for name, event, expected in cases:
            out = subprocess.run([SYSTEM_PYTHON, str(ROOT / "hooks" / "run.py"), name], input=json.dumps(event),
                                 capture_output=True, text=True, env=env)
            self.assertEqual(out.returncode, 0, out.stderr)
            self.assertIn(expected, out.stdout)
        for script in ("usage_report.py", "context_audit.py"):
            out = subprocess.run([SYSTEM_PYTHON, str(ROOT / "scripts" / script), "1"], capture_output=True, text=True, env=env)
            self.assertEqual(out.returncode, 0, out.stderr)
