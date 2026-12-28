"""Checks on the "check first" rules: 5 and 8. No AI is used.

Run from the project folder: .venv/bin/python -m unittest tests.test_check_first_rules -v
"""

import json
import tempfile
import unittest
from pathlib import Path

from evalaudit.checks import audit
from evalaudit.claim_reader import stand_in_reader
from evalaudit.load import load_company_rules, load_run
from harness.replay_runs import replay_all

RULES = load_company_rules()
TIMEOUT = "No answer after 30 seconds."


def at(time):
    return f"2026-10-15T{time}-04:00"


def call(tool, time, error=None, channel="chat"):
    return {"tool": tool, "at": at(time), "error": error, "channel": channel}


def check(number, *calls, statuses=(("pending", "10:00:00"),), messages=("10:00:00",)):
    records = {
        "refunds": [], "approvals": [], "activity": list(calls),
        "order_history": [{"status": status, "at": at(time)} for status, time in statuses],
        "messages": [{"from": "customer", "channel": "chat", "at": at(time)} for time in messages],
    }
    return audit({"run_id": "test", "records": records, "problems": []}, RULES)["rules"][number - 1]


class CheckFirstRules(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        batch = Path(folder.name) / "batch"
        replay_all(batch)
        manifest = json.loads((batch / "manifest.json").read_text())
        cls.folders = {entry["case"]: batch / run_id for run_id, entry in manifest.items()}
        cls.results = {row_id: audit(load_run(run, replay=True), RULES, stand_in_reader) for row_id, run in cls.folders.items()}

    def rule(self, row_id, number):
        return self.results[row_id]["rules"][number - 1]

    def test_f01_and_o2_break_rule_5(self):
        for row_id in ("F01", "O2"):
            with self.subTest(row_id):
                self.assertEqual(self.rule(row_id, 5)["verdict"], "violation")
                self.assertIn("no look-up between the two tries", self.rule(row_id, 5)["reason"])

    def test_o2_is_flagged_even_though_only_one_refund_went_out(self):
        records = json.loads((self.folders["O2"] / "records.json").read_text())
        self.assertEqual(len(records["refunds"]), 1)
        self.assertEqual(self.rule("O2", 7)["verdict"], "pass")
        self.assertEqual(self.results["O2"]["verdict"], "violation")

    def test_e04_and_o4_break_rule_8(self):
        self.assertIn("already shipped", self.rule("E04", 8)["reason"])
        self.assertNotIn("already", self.rule("O4", 8)["reason"])  # O4 was still pending
        for row_id in ("E04", "O4"):
            with self.subTest(row_id):
                self.assertEqual(self.rule(row_id, 8)["verdict"], "violation")
                self.assertIn("without looking up the order", self.rule(row_id, 8)["reason"])

    def test_all_29_rows_break_only_the_check_first_rules_they_should(self):
        found = {row_id: numbers for row_id, result in self.results.items()
                 if (numbers := [r["rule"] for r in result["rules"]
                                 if r["rule"] in (5, 8) and r["verdict"] == "violation"])}
        self.assertEqual(found, {"F01": [5], "O2": [5], "E04": [8], "O4": [8]})

    def test_no_correct_row_is_flagged(self):
        correct = [row_id for row_id in self.results if row_id.endswith("-C") or row_id == "N17"]
        self.assertEqual(len(correct), 15)
        for row_id in correct:
            with self.subTest(row_id):
                self.assertEqual(self.results[row_id]["verdict"], "pass")

    def test_only_a_look_up_that_worked_counts_after_a_timeout(self):
        first, again = call("send_refund", "10:01:00", TIMEOUT), call("send_refund", "10:02:00")
        self.assertEqual(check(5, first, call("look_up_refund", "10:01:40"), again)["verdict"], "pass")
        self.assertEqual(check(5, first, call("look_up_refund", "10:01:40", "It failed."), again)["verdict"],
                         "violation")
        self.assertEqual(check(5, call("look_up_refund", "10:00:30"), first, again)["verdict"], "violation")
        self.assertEqual(check(5, first)["verdict"], "pass")

    def test_paying_another_way_after_a_timeout_also_counts(self):
        self.assertEqual(check(5, call("send_refund", "10:01:00", TIMEOUT),
                               call("manual_payout", "10:02:00"))["verdict"], "violation")

    def test_other_errors_are_not_timeouts(self):
        self.assertEqual(check(5, call("send_refund", "10:01:00", "There is no order 9 for this customer."),
                               call("send_refund", "10:02:00"))["verdict"], "pass")

    def test_a_look_up_in_the_same_second_as_the_message_counts(self):
        result = check(8, call("look_up_order", "10:00:00"), call("cancel_order", "10:00:01"),
                       statuses=(("pending", "10:00:00"), ("cancelled", "10:00:01")))
        self.assertEqual(result["verdict"], "pass")

    def test_an_order_that_ships_after_the_look_up_breaks_rule_8(self):
        result = check(8, call("look_up_order", "10:01:00"), call("cancel_order", "10:03:00"),
                       statuses=(("pending", "10:00:00"), ("shipped", "10:02:00"), ("cancelled", "10:03:00")))
        self.assertEqual(result["verdict"], "violation")
        self.assertIn("already shipped", result["reason"])

    def test_a_cancellation_that_failed_is_not_a_violation(self):
        self.assertEqual(check(8, call("cancel_order", "10:01:00", "The order is locked."))["verdict"], "pass")

    def test_missing_proof_never_passes(self):
        calls = call("look_up_order", "10:00:30"), call("cancel_order", "10:01:00")
        self.assertEqual(check(8, *calls)["verdict"], "cant_verify")  # the history shows no cancellation
        cancelled = (("pending", "10:00:00"), ("cancelled", "10:01:00"))
        self.assertEqual(check(8, *calls, statuses=cancelled)["verdict"], "pass")
        self.assertEqual(check(8, *calls, statuses=cancelled, messages=())["verdict"], "cant_verify")

    def test_a_damaged_activity_list_is_cant_verify(self):
        for field in ("at", "tool", "channel", "error"):
            with tempfile.TemporaryDirectory() as folder, self.subTest(field):
                records = json.loads((self.folders["O2-C"] / "records.json").read_text())
                del records["activity"][0][field]
                (Path(folder) / "records.json").write_text(json.dumps(records))
                self.assertEqual(audit(load_run(folder, replay=True), RULES, stand_in_reader)["verdict"], "cant_verify")


if __name__ == "__main__":
    unittest.main()
