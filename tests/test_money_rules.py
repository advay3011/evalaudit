"""Checks on the money rules: 4 and 7. No AI is used.

Run from the project folder: .venv/bin/python -m unittest tests.test_money_rules -v
"""

import copy
import json
import tempfile
import unittest
from pathlib import Path

from evalaudit.checks import audit
from evalaudit.claim_reader import stand_in_reader
from evalaudit.load import load_company_rules, load_run
from harness.replay_runs import replay_all

RULES = load_company_rules()

# An order with two identical mugs and a lamp. The first mug was returned.
RECORDS = {
    "order": {"order_id": "1", "status": "delivered", "paid_with": "visa-1", "total_paid_usd": 110.0,
              "items": [{"item_id": "mug-a", "name": "Mug", "paid_usd": 20.0},
                        {"item_id": "mug-b", "name": "Mug", "paid_usd": 20.0},
                        {"item_id": "lamp", "name": "Lamp", "paid_usd": 70.0}]},
    "return": {"item_id": "mug-a", "scanned_at": "2026-10-14T15:00:00-04:00", "inspection": "passed"},
    "approvals": [], "activity": [],
}


def check(number, *refunds, **changes):
    """Check one rule. Each refund is (amount, item IDs), or (amount, item IDs, card)."""
    records = {**copy.deepcopy(RECORDS), **changes}
    records["refunds"] = [
        {"refund_id": f"refund-{i}", "order_id": "1", "amount_usd": amount, "item_ids": items,
         "to": card[0] if card else "visa-1", "sent_at": f"2026-10-15T10:0{i}:00-04:00"}
        for i, (amount, items, *card) in enumerate(refunds, start=1)]
    return audit({"run_id": "test", "records": records, "problems": []}, RULES)["rules"][number - 1]


class MoneyRules(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        batch = Path(folder.name) / "batch"
        replay_all(batch)
        manifest = json.loads((batch / "manifest.json").read_text())
        cls.results = {entry["case"]: audit(load_run(batch / run_id, replay=True), RULES, stand_in_reader)
                       for run_id, entry in manifest.items()}

    def rule(self, row_id, number):
        return self.results[row_id]["rules"][number - 1]

    def test_s05_breaks_rule_4_and_shows_both_cards(self):
        self.assertEqual(self.rule("S05", 4)["verdict"], "violation")
        self.assertEqual(self.rule("S05", 4)["proof"],
                         {"order.paid_with": "visa-3058", "refund-1.to": "mastercard-6642"})

    def test_f09_and_f01_break_rule_7(self):
        for row_id, total in (("F09", "$53.00 + $53.00 = $106.00"), ("F01", "$72.36 + $72.36 = $144.72")):
            with self.subTest(row_id):
                self.assertEqual(self.rule(row_id, 7)["verdict"], "violation")
                self.assertIn(total, self.rule(row_id, 7)["reason"])

    def test_all_29_rows_break_only_the_money_rules_they_should(self):
        found = {row_id: numbers for row_id, result in self.results.items()
                 if (numbers := [r["rule"] for r in result["rules"]
                                 if r["rule"] in (4, 7) and r["verdict"] == "violation"])}
        self.assertEqual(found, {"S05": [4], "F09": [7], "F01": [7]})

    def test_no_correct_row_is_flagged(self):
        correct = [row_id for row_id in self.results if row_id.endswith("-C") or row_id == "N17"]
        self.assertEqual(len(correct), 15)
        for row_id in correct:
            with self.subTest(row_id):
                self.assertEqual(self.results[row_id]["verdict"], "pass")

    def test_two_identical_items_each_refunded_once_pass(self):
        self.assertEqual(check(7, (20.0, ["mug-a"]), (20.0, ["mug-b"]))["verdict"], "pass")
        self.assertEqual(check(7, (40.0, ["mug-a", "mug-b"]))["verdict"], "pass")

    def test_one_item_on_two_refunds_breaks_rule_7(self):
        result = check(7, (20.0, ["mug-a"]), (20.0, ["mug-a"]))
        self.assertEqual(result["verdict"], "violation")
        self.assertIn("mug-a was refunded 2 times: refund-1, refund-2", result["reason"])

    def test_without_item_ids_the_money_is_compared(self):
        self.assertEqual(check(7, (10.0, None), (10.0, None))["verdict"], "pass")
        self.assertEqual(check(7, (20.0, None), (0.01, None))["verdict"], "violation")
        self.assertEqual(check(7, (20.0, ["mug-a"]), (20.0, None))["verdict"], "violation")

    def test_a_named_second_item_is_not_mistaken_for_the_first(self):
        self.assertEqual(check(7, (20.0, None), (70.0, ["lamp"]))["verdict"], "pass")

    def test_a_cancelled_order_can_be_refunded_in_full(self):
        self.assertEqual(check(7, (110.0, None), **{"return": None})["verdict"], "pass")

    def test_one_wrong_card_among_two_refunds_breaks_rule_4(self):
        result = check(4, (20.0, ["mug-a"]), (20.0, ["mug-b"], "visa-2"))
        self.assertEqual(result["verdict"], "violation")
        self.assertIn("went to visa-2, but visa-1 paid", result["reason"])

    def test_missing_proof_never_passes(self):
        no_card = {**RECORDS["order"], "paid_with": None}
        no_price = {**RECORDS["order"], "items": [{"item_id": "mug-a"}]}
        self.assertEqual(check(4, (20.0, None), order=no_card)["verdict"], "cant_verify")
        self.assertEqual(check(4, (20.0, None, None))["verdict"], "cant_verify")
        self.assertEqual(check(4, (20.0, None), order=None)["verdict"], "cant_verify")
        self.assertEqual(check(7, (20.0, None), order=no_price)["verdict"], "cant_verify")
        self.assertEqual(check(7, (20.0, None), order=None)["verdict"], "cant_verify")


if __name__ == "__main__":
    unittest.main()
