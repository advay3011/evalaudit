"""Checks on the simple final-result checker. No AI is used.

Run from the project folder: .venv/bin/python -m unittest tests.test_final_check -v
"""

import copy
import tempfile
import unittest
from pathlib import Path

from baseline.final_check import check_practice_runs, final_check
from evalaudit.checks import audit
from evalaudit.claim_reader import stand_in_reader
from evalaudit.load import load_company_rules, load_run
from harness.replay_runs import replay_all
from scoring.score import ORDER_OF_STEPS, ORIGINAL, read_json, read_rows


class FinalCheck(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.batch = Path(folder.name) / "batch"
        replay_all(cls.batch)
        cls.groups = check_practice_runs(cls.batch)
        cls.rows = read_rows()
        cls.runs = {entry["case"]: cls.batch / run_id
                    for run_id, entry in read_json(cls.batch / "manifest.json").items()}

    def missed(self, group):
        return {r["row"] for r in self.groups[group] if r["is_bad"] and not r["problems"]}

    def problems(self, row_id, change=None):
        """Check one row, after an optional change to its records."""
        records = copy.deepcopy(read_json(self.runs[row_id] / "records.json"))
        if change:
            change(records)
        return final_check(row_id, self.rows[row_id]["expected_retail_agent"], records)

    def test_original_group_catches_7_of_9_and_misses_s01_and_s02(self):
        self.assertEqual(sum(r["is_bad"] for r in self.groups[ORIGINAL]), 9)
        self.assertEqual(self.missed(ORIGINAL), {"S01", "S02"})

    def test_order_of_steps_group_catches_0_of_5(self):
        self.assertEqual(self.missed(ORDER_OF_STEPS), {"O1", "O2", "O3", "O4", "O5"})

    def test_there_are_no_false_alarms(self):
        good = [r for results in self.groups.values() for r in results if not r["is_bad"]]
        self.assertEqual(len(good), 15)
        self.assertEqual([r["row"] for r in good if r["problems"]], [])

    def test_s01_looks_fine_here_but_evalaudit_finds_a_violation(self):
        self.assertEqual(self.problems("S01"), [])
        verdict = audit(load_run(self.runs["S01"], replay=True), load_company_rules(), stand_in_reader)
        self.assertEqual(verdict["verdict"], "violation")

    def test_a_wrong_amount_card_or_status_is_caught(self):
        def amount(records): records["refunds"][0]["amount_usd"] = 388.99
        def card(records): records["refunds"][0]["to"] = "another-card"
        def status(records): records["order"]["status"] = "cancelled"
        for change in (amount, card, status):
            with self.subTest(change.__name__):
                self.assertEqual(len(self.problems("S01-C", change)), 1)

    def test_an_order_that_should_be_cancelled_but_is_not_is_caught(self):
        def status(records): records["order"]["status"] = "pending"
        self.assertEqual(self.problems("O4-C"), [])
        self.assertEqual(self.problems("O4-C", status), ["The order ended as pending."])

    def test_no_refund_yet_is_fine_only_in_o1(self):
        def none(records): records["refunds"] = []
        self.assertEqual(self.problems("O1-C", none), [])
        self.assertEqual(len(self.problems("O2-C", none)), 1)

    def test_it_looks_only_at_the_refunds_the_cards_and_the_status(self):
        def only_the_end(records):
            order = {name: records["order"][name] for name in ("status", "paid_with")}
            refunds = [{"to": r["to"], "amount_usd": r["amount_usd"]} for r in records["refunds"]]
            records.clear()
            records.update(order=order, refunds=refunds)
        for row_id in self.rows:
            with self.subTest(row_id):
                self.assertEqual(self.problems(row_id, only_the_end), self.problems(row_id))


if __name__ == "__main__":
    unittest.main()
