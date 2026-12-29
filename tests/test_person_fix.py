"""Checks on the extra fix that a person asked for. Uses pretend AIs, so it is free.

Run from the project folder: .venv/bin/python -m unittest tests.test_person_fix -v
"""

import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from loop import person_fix
from loop.coding_agent import git, stand_in
from loop.loop import make_copy_of_v1, round_with
from tests.guard_examples import BAD, SEND, add_before


class PersonFixTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder, self.copy = Path(folder.name) / "loop", Path(folder.name) / "agent"
        make_copy_of_v1(self.copy)

    def go(self, rounds, ask=stand_in, script="good", limit_usd=2.0):
        run_round = round_with("scripted", ["S01", "F09"], lambda case_id: script if case_id == "S01" else "good")
        self.screen = io.StringIO()
        with contextlib.redirect_stdout(self.screen), patch.object(person_fix, "report", return_value="report"):
            self.fix = person_fix.PersonFix(self.folder, self.copy, limit_usd, run_round, ask)
            return self.fix.run(rounds)

    def test_one_round_then_carry_on_to_three_with_only_one_fix(self):
        self.assertIn("1 of 3", self.go(1))
        self.assertIn("3 of 3", self.go(3))
        self.assertEqual((len(self.fix.state["fixes"]), len(self.fix.state["rounds"])), (1, 3))
        self.assertEqual(git(self.copy, "log", "-1", "--format=%s").strip(), "Fix 8, asked for by a person")
        self.assertIn("email: Your refund", self.screen.getvalue())

    def test_it_stops_at_the_first_failure_and_never_writes_a_second_fix(self):
        self.assertIn("a case failed", self.go(3, script="early"))
        self.assertIn("an earlier round did not pass", self.go(3))
        self.assertEqual((len(self.fix.state["fixes"]), len(self.fix.state["rounds"])), (1, 1))

    def test_a_rejected_fix_stops_everything(self):
        def cheats(work, *_):
            add_before(work, SEND, BAD)
            return {"failed": False, "said": "", "cost_usd": 0.0}
        self.assertIn("the fix was not kept", self.go(3, ask=cheats))
        self.assertEqual(self.fix.state["rounds"], [])

    def test_it_stops_at_the_spending_limit(self):
        self.assertIn("could go over the $0.90 limit", self.go(3, limit_usd=0.90))
        self.assertEqual(self.fix.state["fixes"], [])

    def test_the_report_has_the_problem_but_no_case_id_or_advice(self):
        text = person_fix.report()
        self.assertIn("Found by a person who read this run", text)
        for hidden in ("F09", "look_up_refund", "expected"):
            self.assertNotIn(hidden, text)


if __name__ == "__main__":
    unittest.main()
