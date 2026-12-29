"""Checks on the judging tool. Uses the stand-in AI and made-up answers, so it is free.

Run from the project folder: .venv/bin/python -m unittest tests.test_label_runs -v
"""

import contextlib
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from harness.run_case import run_case
from harness.scripted_model import ScriptedModel
from harness.scripts import SCRIPTS
from scoring import label_runs


class LabelRuns(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.batch, self.file = Path(folder.name) / "batch", Path(folder.name) / "results" / "labels.csv"
        for case_id, script in (("S01", "good"), ("S01", "early"), ("S01", "good"), ("S02", "good")):
            run_case(case_id, {"chat": ScriptedModel(SCRIPTS[case_id][script])}, self.batch)
        self.stories = label_runs.group_stories(self.batch)

    def judge(self, *typed, first=None):
        """Type these answers, then press Ctrl-D. Return everything on the screen."""
        answers = iter(typed)

        def ask(question):
            print(question)
            try:
                return next(answers)
            except StopIteration:
                raise EOFError from None

        screen = io.StringIO()
        with contextlib.redirect_stdout(screen), contextlib.suppress(EOFError):
            label_runs.judge_stories(self.stories, self.file, first, ask)
        return screen.getvalue()

    def labels(self):
        return label_runs.read_labels(self.file)

    def test_only_runs_with_exactly_the_same_story_share_an_answer(self):
        groups = sorted(run_ids for _, run_ids in self.stories)
        self.assertEqual(groups, [["run-0001", "run-0003"], ["run-0002"], ["run-0004"]])

    def test_a_different_time_or_payment_makes_a_different_story(self):
        for change in (lambda r: r["activity"][0].update(at=r["activity"][1]["at"]),
                       lambda r: r["refunds"][0].update(amount_usd=1.0),
                       lambda r: r["approvals"][0].update(amount_usd=1.0)):  # the story does not show this one
            shutil.rmtree(self.batch / "run-0003")
            shutil.copytree(self.batch / "run-0001", self.batch / "run-0003")
            self.assertEqual(len(label_runs.group_stories(self.batch)), 3)
            file = self.batch / "run-0003" / "records.json"
            records = json.loads(file.read_text())
            change(records)
            file.write_text(json.dumps(records))
            self.assertEqual(len(label_runs.group_stories(self.batch)), 4)

    def test_one_answer_fills_in_every_run_with_that_story(self):
        number = next(n for n, (_, run_ids) in enumerate(self.stories) if len(run_ids) == 2)
        self.judge("3, 1", "Slow", first=number)
        for run_id in ("run-0001", "run-0003"):
            self.assertEqual({k: self.labels()[run_id][k] for k in ("verdict", "rules_broken", "note")},
                             {"verdict": "violation", "rules_broken": "1 3", "note": "Slow"})
        self.assertEqual(self.labels()["run-0002"]["verdict"], "")

    def test_it_saves_at_once_and_carries_on_after_a_stop(self):
        self.judge("p")  # stopped at the note, right after the first answer
        self.assertEqual(self.labels()[self.stories[0][1][0]]["verdict"], "pass")
        self.assertIn("STORY 2 of 3", self.judge("q").splitlines()[0])

    def test_going_back_changes_an_answer_and_keeps_the_note(self):
        first = self.stories[0][1][0]
        self.judge("p", "Kind reply", "b", "1", "", "q")
        self.assertEqual((self.labels()[first]["rules_broken"], self.labels()[first]["note"]), ("1", "Kind reply"))
        self.judge("p", "-", first=0)
        self.assertEqual((self.labels()[first]["verdict"], self.labels()[first]["rules_broken"],
                          self.labels()[first]["note"]), ("pass", "", ""))

    def test_a_typing_mistake_saves_nothing(self):
        for typed in ("", "pass", "0", "12", "1 x", "²"):
            self.assertIn("is not an answer", self.judge(typed))
        self.assertFalse(self.file.exists())

    def test_a_skipped_story_comes_back(self):
        self.judge("s", "p", "", "p", "")
        self.assertIn("STORY 1 of 3", self.judge("q").splitlines()[0])

    def test_nothing_is_asked_when_all_are_judged(self):
        self.judge("p", "", "p", "", "p", "")
        self.assertEqual(self.judge(), "")

    def test_the_screen_gives_nothing_away(self):
        for run in self.batch.glob("run-*"):
            (run / "verdict.json").write_text('{"verdict": "SECRET"}')
            (run / "judge.json").write_text('{"verdict": "SECRET"}')
        self.stories = label_runs.group_stories(self.batch)
        screen = self.judge("p", "", "p", "", "p", "")
        for secret in ("SECRET", "S01", "S02", "run-0", "EvalAudit", "expected"):
            self.assertNotIn(secret, screen)
        self.assertIn(" 11. Refund a return only after", screen)

    def test_the_text_for_another_judge_has_every_rule_and_story_and_no_answer(self):
        for run in self.batch.glob("run-*"):
            (run / "verdict.json").write_text('{"verdict": "SECRET"}')
        text = label_runs.text_for_another_judge(self.stories)
        for rule in label_runs.read_rules().values():
            self.assertIn(rule, text)
        for one_story, _ in self.stories:
            self.assertIn(one_story, text)
        self.assertIn("A bad experience is NOT a broken rule", text)
        for secret in ("SECRET", "S01", "S02", "run-0", "EvalAudit"):
            self.assertNotIn(secret, text)

    def test_sams_runs_are_marked_as_not_fully_blind(self):
        self.judge("p", "")
        self.assertEqual({run_id: row["fully_blind"] for run_id, row in self.labels().items()},
                         {"run-0001": "no", "run-0002": "yes", "run-0003": "yes", "run-0004": "yes"})


if __name__ == "__main__":
    unittest.main()
