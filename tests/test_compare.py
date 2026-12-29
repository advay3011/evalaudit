"""Checks on the comparison tables. Uses made-up answers and opinions, so it is free.

Run from the project folder: .venv/bin/python -m unittest tests.test_compare -v
"""

import contextlib
import csv
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from harness.run_case import run_case
from harness.scripted_model import ScriptedModel
from harness.scripts import SCRIPTS
from scoring import compare


def label(verdict="pass", rules=""):
    return {"verdict": verdict, "rules_broken": rules}


class Compare(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.project = Path(folder.name)
        self.batch = self.project / "runs" / "v1"
        # run, script, made-up AI judge opinion, made-up EvalAudit verdict
        for case_id, script, judge, evalaudit in (
                ("S01", "early", [3], [1]), ("S01", "good", [11], []), ("O5", "good", [], None)):
            run = run_case(case_id, {"chat": ScriptedModel(SCRIPTS[case_id][script])}, self.batch)
            (run / "judge.json").write_text(json.dumps(
                {"verdict": "violation" if judge else "pass", "rules_broken": judge}))
            (run / "verdict.json").write_text(json.dumps({
                "partial": False, "verdict": "cant_verify" if evalaudit is None else "violation" if evalaudit else "pass",
                "rules": [{"rule": rule, "verdict": "violation"} for rule in evalaudit or []]}))
        self.manifest = compare.read_json(self.batch / "manifest.json")
        self.labels = {"run-0001": label("violation", "1"), "run-0002": label(), "run-0003": label()}

    def run_live(self):
        screen = io.StringIO()
        with patch.object(compare, "PROJECT", self.project), \
                patch.object(compare, "read_labels", return_value=self.labels), \
                contextlib.redirect_stdout(screen), contextlib.redirect_stderr(screen):
            with contextlib.suppress(SystemExit):
                compare.main(["--live"])
        return screen.getvalue()

    def test_the_numbers_are_right_and_the_groups_stay_apart(self):
        lines = compare.collect(self.batch, compare.live_answers(self.manifest, self.labels))
        original = [line for line in lines if line["group"] == compare.ORIGINAL]
        steps = [line for line in lines if line["group"] == compare.ORDER_OF_STEPS]
        self.assertEqual((len(original), len(steps)), (2, 1))
        self.assertEqual(list(compare.count(original, "final_check").values()), ["0 of 1", "-", "0 of 1", "0"])
        self.assertEqual(list(compare.count(original, "ai_judge").values()), ["1 of 1", "0 of 1", "1 of 1", "0"])
        self.assertEqual(list(compare.count(original, "evalaudit").values()), ["1 of 1", "1 of 1", "0 of 1", "0"])
        self.assertEqual(list(compare.count(steps, "evalaudit").values()), ["0 of 0", "0 of 0", "0 of 1", "1"])

    def test_one_missing_label_stops_the_live_table_and_shows_no_result(self):
        for missing in (label(""), None):
            self.labels["run-0003"] = missing or {}
            screen = self.run_live()
            self.assertIn("1 of 3 live runs are not judged yet", screen)
            for word in ("caught", "alarm", "EvalAudit", "violation"):
                self.assertNotIn(word, screen)
            self.assertFalse((self.project / "results").exists())

    def test_a_label_that_makes_no_sense_stops_it(self):
        for bad in (label("violation"), label("pass", "1"), label("violation", "12"), label("maybe", "1")):
            self.labels["run-0002"] = bad
            self.assertIn("run-0002 makes no sense", self.run_live())

    def test_every_number_can_be_traced_to_a_run(self):
        self.assertIn("LIVE RUNS", self.run_live())
        with open(self.project / "results" / "comparison-live.csv", newline="") as file:
            lines = list(csv.DictReader(file))
        self.assertEqual([line["run_id"] for line in lines], ["run-0001", "run-0002", "run-0003"])
        self.assertEqual((lines[0]["right_rules"], lines[0]["evalaudit_rules"], lines[0]["ai_judge_rules"]), ("1", "1", "3"))

    def test_the_practice_answers_come_from_the_golden_dataset(self):
        answers = compare.scripted_answers({"a": {"case": "S01"}, "b": {"case": "S01-C"}, "c": {"case": "N17"}})
        self.assertEqual(answers, {"a": [1], "b": [], "c": []})


if __name__ == "__main__":
    unittest.main()
