"""Tests for hooks/trim_test_output.py. Run: python3 -m unittest discover -s tests"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HOOK = Path(__file__).resolve().parent.parent / "hooks" / "trim_test_output.py"


def run_hook(event: dict, data_dir: str) -> tuple[int, str, str]:
    env = {**os.environ, "CLAUDE_PLUGIN_DATA": data_dir}
    p = subprocess.run([sys.executable, str(HOOK)], input=json.dumps(event), capture_output=True, text=True, env=env)
    return p.returncode, p.stdout, p.stderr


def bash_event(command: str, stdout: str, **extra) -> dict:
    return {"hook_event_name": "PostToolUse", "tool_name": "Bash", "tool_input": {"command": command},
            "tool_response": {"stdout": stdout, "stderr": "", "interrupted": False, **extra}}


def passing_log(n: int) -> str:
    return "\n".join([f"tests/test_mod.py::test_case_{i} PASSED" for i in range(n)] + [f"===== {n} passed in 1.2s ====="])


class TrimTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.mkdtemp()

    def test_non_test_command_untouched(self) -> None:
        code, out, _ = run_hook(bash_event("ls -la", passing_log(500)), self.tmp)
        self.assertEqual((code, out), (0, ""))

    def test_short_log_untouched(self) -> None:
        code, out, _ = run_hook(bash_event("pytest -q", passing_log(50)), self.tmp)
        self.assertEqual((code, out), (0, ""))

    def test_long_passing_log_shortened_and_saved(self) -> None:
        log = passing_log(1000)
        code, out, _ = run_hook(bash_event("python -m pytest -v", log, returnCodeInterpretation="ok"), self.tmp)
        self.assertEqual(code, 0)
        updated = json.loads(out)["hookSpecificOutput"]["updatedToolOutput"]
        self.assertLess(len(updated["stdout"].splitlines()), 100)
        self.assertIn("1000 passed", updated["stdout"])  # summary line at the end is kept
        self.assertEqual(updated["returnCodeInterpretation"], "ok")  # other fields preserved
        self.assertFalse(updated["interrupted"])
        log_path = updated["stdout"].splitlines()[0].split("Full log: ")[1].rstrip("]")
        self.assertIn(log, Path(log_path).read_text())  # full log is recoverable

    def test_failure_lines_in_middle_are_kept(self) -> None:
        lines = passing_log(1000).splitlines()
        lines[500] = "tests/test_mod.py::test_case_500 FAILED - AssertionError: 2 != 3"
        code, out, _ = run_hook(bash_event("npm test", "\n".join(lines)), self.tmp)
        updated = json.loads(out)["hookSpecificOutput"]["updatedToolOutput"]
        self.assertIn("test_case_500 FAILED - AssertionError", updated["stdout"])

    def test_interrupted_untouched(self) -> None:
        event = bash_event("pytest", passing_log(1000))
        event["tool_response"]["interrupted"] = True
        code, out, _ = run_hook(event, self.tmp)
        self.assertEqual((code, out), (0, ""))

    def test_other_tool_untouched(self) -> None:
        code, out, _ = run_hook({"tool_name": "Read", "tool_input": {}, "tool_response": {}}, self.tmp)
        self.assertEqual((code, out), (0, ""))

    def test_broken_input_is_non_blocking_error(self) -> None:
        p = subprocess.run([sys.executable, str(HOOK)], input="not json", capture_output=True, text=True)
        self.assertEqual(p.returncode, 1)
        self.assertEqual(p.stdout, "")
        self.assertIn("perfect-claude", p.stderr)

    def test_old_logs_pruned(self) -> None:
        for _ in range(55):
            run_hook(bash_event("go test ./...", passing_log(300)), self.tmp)
        self.assertLessEqual(len(list((Path(self.tmp) / "test-logs").glob("*.log"))), 50)


if __name__ == "__main__":
    unittest.main()
