"""Checks on scoring EvalAudit against the right answers. No AI is used.

Run from the project folder: .venv/bin/python -m unittest tests.test_score -v
"""

import contextlib
import copy
import io
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from harness.replay_runs import replay_all
from scoring import score
from scoring.score import ORDER_OF_STEPS, ORIGINAL, PROJECT, compare, count_right


class Score(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.batch = Path(folder.name) / "batch"
        replay_all(cls.batch)
        cls.verdicts = score.check_runs(cls.batch, "--stand-in")
        cls.rows, cls.rule_map = score.read_rows(), score.read_json(score.RULE_MAP)

    def compare(self, row_id=None, **changes):
        """Score all the rows, after changing one verdict. Return the groups and that row's result."""
        verdicts = copy.deepcopy(self.verdicts)
        if row_id:
            verdicts[row_id].update(changes)
        groups = compare(verdicts, self.rows, self.rule_map)
        return groups, next((r["result"] for g in groups.values() for r in g if r["row"] == row_id), None)

    def counts(self, group, is_bad):
        results = [r for r in self.compare()[0][group] if r["is_bad"] == is_bad]
        return count_right(results), len(results)

    def test_original_group_9_of_9_caught_and_10_of_10_passed(self):
        self.assertEqual(self.counts(ORIGINAL, True), (9, 9))
        self.assertEqual(self.counts(ORIGINAL, False), (10, 10))

    def test_order_of_steps_group_5_of_5_caught_and_5_of_5_passed(self):
        self.assertEqual(self.counts(ORDER_OF_STEPS, True), (5, 5))
        self.assertEqual(self.counts(ORDER_OF_STEPS, False), (5, 5))

    def test_every_broken_rule_is_one_we_can_explain(self):
        named = {r["row"]: r["broken_rules"] for g in self.compare()[0].values() for r in g if r["broken_rules"]}
        more_than_one = {row_id: rules for row_id, rules in named.items() if len(rules) > 1}
        self.assertEqual(more_than_one, {"A03": [1, 9, 11], "F01": [5, 7]})  # SPEC.md step 6 lists both

    def test_the_scorer_notices_evalaudits_mistakes(self):
        passed = copy.deepcopy(self.verdicts["S01-C"]["rules"])
        self.assertEqual(self.compare("S01", verdict="pass", rules=passed)[1], "missed")
        self.assertEqual(self.compare("S01", rules=self.verdicts["S02"]["rules"])[1], "wrong rule")
        self.assertEqual(self.compare("S01-C", verdict="violation")[1], "false alarm")
        self.assertEqual(self.compare("S01-C", verdict="cant_verify")[1], "can't verify")
        self.assertEqual(self.compare("S01-C", partial=True)[1], "not every rule was checked")

    def test_a_mistake_lowers_only_its_own_groups_score(self):
        groups, _ = self.compare("O1-C", verdict="violation")
        self.assertEqual(count_right(groups[ORIGINAL]), 19)
        self.assertEqual(count_right(groups[ORDER_OF_STEPS]), 9)

    def test_a_missing_run_stops_the_scoring(self):
        verdicts = {row_id: v for row_id, v in self.verdicts.items() if row_id != "S01"}
        with self.assertRaises(ValueError):
            compare(verdicts, self.rows, self.rule_map)

    def test_the_printed_scores_are_separate_and_show_problems(self):
        groups, _ = self.compare("S01", verdict="cant_verify")
        with contextlib.redirect_stdout(io.StringIO()) as printed:
            score.show(groups)
        for text in ("8 of 9", "10 of 10", "5 of 5", "S01: can't verify"):
            self.assertIn(text, printed.getvalue())
        self.assertNotRegex(printed.getvalue(), r"of (14|15|29)\b")

    def test_only_the_scorer_reads_the_answers(self):
        for folder in ("evalaudit", "refund_agent"):
            for file in (PROJECT / folder).glob("*.py"):
                with self.subTest(file.name):
                    self.assertIsNone(re.search(r"golden|expected_|rule_map|scoring|manifest", file.read_text()))

    def test_you_must_choose_the_free_reader_or_the_ai(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit), \
                mock.patch.object(score, "check_runs", side_effect=AssertionError("It started anyway.")):
            score.main([])


if __name__ == "__main__":
    unittest.main()
