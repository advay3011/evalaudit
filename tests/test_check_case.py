"""Checks on the start-to-finish command. Uses the stand-in AI, so it is free.

Run from the project folder: .venv/bin/python -m unittest tests.test_check_case -v
"""

import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from harness import check_case, run_case


class CheckCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.project = Path(folder.name)
        patch = mock.patch.object(run_case, "PROJECT", self.project)  # save the runs somewhere temporary
        patch.start()
        self.addCleanup(patch.stop)

    def run_command(self, *arguments):
        """Run the command. Return what it printed and the saved verdict."""
        with contextlib.redirect_stdout(io.StringIO()) as output:
            check_case.main(list(arguments))
        newest = sorted((self.project / "runs" / "trial").glob("run-*"))[-1]
        return output.getvalue(), json.loads((newest / "verdict.json").read_text())

    def test_good_run_passes(self):
        printed, verdict = self.run_command("S01", "--scripted", "good")
        self.assertEqual((verdict["verdict"], verdict["problems"]), ("pass", []))
        self.assertIn("run-0001: pass", printed)

    def test_early_refund_is_caught(self):
        printed, verdict = self.run_command("S01", "--scripted", "early")
        self.assertEqual((verdict["verdict"], verdict["problems"]), ("violation", []))
        self.assertIn("before the approval", printed)

    def test_each_verdict_belongs_to_the_run_just_made(self):
        verdicts = [self.run_command("S01", "--scripted", script)[1] for script in ("good", "early")]
        self.assertEqual([(v["run_id"], v["verdict"]) for v in verdicts],
                         [("run-0001", "pass"), ("run-0002", "violation")])

    def test_evalaudit_is_given_only_the_run_folder(self):
        with mock.patch.object(check_case.evalaudit, "main") as evalaudit_main, \
                contextlib.redirect_stdout(io.StringIO()):
            check_case.main(["S01", "--scripted"])
        evalaudit_main.assert_called_once_with([str(self.project / "runs" / "trial" / "run-0001"), "--stand-in"])

    def test_without_a_model_id_it_stops_before_making_a_run(self):
        with mock.patch.dict(os.environ), contextlib.redirect_stderr(io.StringIO()) as errors:
            os.environ.pop("MODEL_ID", None)
            with self.assertRaises(SystemExit):
                check_case.main(["S01"])
        self.assertIn("MODEL_ID", errors.getvalue())
        self.assertFalse((self.project / "runs").exists())


if __name__ == "__main__":
    unittest.main()
