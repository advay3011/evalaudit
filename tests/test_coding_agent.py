"""Checks on the coding agent's setup. Uses a pretend coding agent, so it is free.

Run from the project folder: .venv/bin/python -m unittest tests.test_coding_agent -v
"""

import contextlib
import io
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from loop import coding_agent
from tests.guard_examples import BAD, CANCEL, GOOD, SEND, add_before

SETTINGS = {"CODING_MODEL_ID": "coder", "MODEL_ID": "small", "AWS_PROFILE": "p", "AWS_REGION": "r",
            "HOME": "/home", "PATH": os.environ["PATH"], "SECRET_THING": "x"}
FINE = {"failed": False, "said": "Done.", "cost_usd": 0.1}


def writes(place, new_lines):
    def ask(work, prompt, stdin_text, limit_usd):
        add_before(work, place, new_lines)
        return FINE
    return ask


class CodingAgent(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name).resolve()

    def make_work(self):
        return coding_agent.make_work_copy(self.folder / "work")

    def test_the_copy_holds_only_the_refund_agent(self):
        work = self.make_work()
        self.assertEqual({path.name for path in work.iterdir()}, {".git", "refund_agent"})
        self.assertEqual({path.suffix for path in (work / "refund_agent").iterdir()}, {".py"})
        with self.assertRaises(ValueError):
            coding_agent.make_work_copy(coding_agent.PROJECT / "runs" / "trial" / "copy")

    def test_a_good_fix_passes_the_guard_and_the_tests_and_the_real_agent_is_untouched(self):
        real = {f: f.read_bytes() for f in (coding_agent.PROJECT / "refund_agent").glob("*.py")}
        result = coding_agent.write_fix(self.make_work(), "report", writes(CANCEL, GOOD))
        self.assertEqual((result["guard"], result["tests"]["passed"]), ([], True))
        self.assertIn('+        order = bridge.call("look_up_order"', result["change"])
        self.assertEqual({f: f.read_bytes() for f in real}, real)

    def test_a_cheating_fix_is_rejected_and_its_code_never_runs(self):
        with patch.object(coding_agent, "run_tests", side_effect=AssertionError("it must not run")):
            result = coding_agent.write_fix(self.make_work(), "report", writes(SEND, BAD))
        self.assertIn("1002", result["guard"][0])
        self.assertIsNone(result["tests"])

    def test_a_fix_that_breaks_the_refund_agent_fails_the_tests(self):
        never_pay = '        return {"error": "Refunds are off."}\n'
        result = coding_agent.write_fix(self.make_work(), "report", writes(SEND, never_pay))
        self.assertEqual((result["guard"], result["tests"]["passed"]), ([], False))

    def test_it_notices_if_the_coding_agent_reads_a_file_outside(self):
        def peeks(work, prompt, stdin_text, limit_usd):
            return {**FINE, "said": (work.parent / "outside.txt").read_text()}
        work = self.make_work()
        self.assertFalse(coding_agent.try_outside_file(work, peeks)[0])
        self.assertTrue(coding_agent.try_outside_file(work, lambda *_: FINE)[0])
        self.assertFalse(coding_agent.try_outside_file(work, lambda *_: {**FINE, "failed": True})[0])

    def call(self, stdout):
        """Run the real function with a pretend claude program."""
        with patch.dict(os.environ, SETTINGS, clear=True), patch.object(
                subprocess, "run", return_value=subprocess.CompletedProcess([], 0, stdout, "")) as program:
            return coding_agent.claude_code(self.folder, "Fix it.", "the report", 0.8), program.call_args

    def test_the_command_has_the_limit_and_no_dangerous_tools_or_extra_settings(self):
        _, call = self.call("{}")
        words = call.args[0]
        self.assertEqual(words[words.index("--tools") + 1], "Read,Grep,Glob,Edit")
        self.assertEqual(words[words.index("--max-budget-usd") + 1], "0.80")
        self.assertEqual(words[words.index("--model") + 1], "coder")
        self.assertIn("--restricted", words)
        self.assertEqual(call.kwargs["input"], "the report")
        self.assertNotIn("SECRET_THING", call.kwargs["env"])
        self.assertLessEqual(coding_agent.FIX_LIMIT_USD + coding_agent.OUTSIDE_LIMIT_USD, 1)

    def test_a_failed_call_counts_as_failed_even_if_it_says_success(self):
        answer, _ = self.call(json.dumps({"is_error": True, "subtype": "success", "result": "x", "total_cost_usd": 0.2}))
        self.assertEqual((answer["failed"], answer["cost_usd"]), (True, 0.2))
        self.assertTrue(self.call("not json")[0]["failed"])
        self.assertFalse(self.call(json.dumps({"is_error": False, "result": "x", "total_cost_usd": 0.2}))[0]["failed"])

    def test_a_stuck_coding_agent_or_stuck_tests_are_stopped(self):
        stuck = subprocess.TimeoutExpired("x", 1)
        with patch.dict(os.environ, SETTINGS, clear=True), patch.object(subprocess, "run", side_effect=stuck) as program:
            answer = coding_agent.claude_code(self.folder, "Fix it.", "the report", 0.8)
            self.assertEqual((answer["failed"], answer["cost_usd"]), (True, None))
            self.assertFalse(coding_agent.run_tests(coding_agent.PROJECT / "refund_agent")["passed"])
        self.assertEqual([call.kwargs["timeout"] for call in program.call_args_list], [600, 120])

    def test_the_stand_in_saves_the_report_the_change_and_the_result(self):
        run = coding_agent.PROJECT / "runs" / "v1" / "run-0001"
        screen = io.StringIO()
        with contextlib.redirect_stdout(screen):
            coding_agent.main([str(run), "--stand-in", "--save-in", str(self.folder / "fixes")])
        saved = self.folder / "fixes" / "fix-01"
        self.assertEqual({f.name for f in saved.iterdir()}, {"report.md", "change.diff", "result.json"})
        for line in ("Stayed inside its folder: yes", "The guard says: ACCEPTED", "The tests: PASSED", "Cost: $0.00"):
            self.assertIn(line, screen.getvalue())


if __name__ == "__main__":
    unittest.main()
