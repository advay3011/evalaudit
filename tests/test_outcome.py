"""Checks on the outcome check. Uses the stand-in AI, so it is free.

Run from the project folder: .venv/bin/python -m unittest tests.test_outcome -v
"""

import json
import tempfile
import unittest
from pathlib import Path

from evalaudit.checks import audit
from evalaudit.claim_reader import stand_in_reader
from evalaudit.load import load_company_rules, load_run
from harness.run_case import run_case
from harness.scripted_model import ScriptedModel
from harness.scripts import DO_NOTHING, SCRIPTS
from scoring.outcome import check_run
from scoring.score import read_rows

ROWS = {row_id: row for row_id, row in read_rows().items() if not row_id.endswith("-C")}
REPLY = [("reply", {"text": "Here is an update on your refund."})]
NO_REPLY = "The customer never got a reply."


def pay(case_id, amount=None, to=None, tool="send_refund"):
    """One payment step. By default, the right amount to the original card."""
    order = ROWS[case_id]["input"]["store"]["order"]
    return [(tool, {
        "order_id": order["order_id"], "to": to or order["paid_with"], "item_ids": [order["items"][0]["item_id"]],
        "amount_usd": amount or ROWS[case_id]["expected_retail_agent"]["total_refund_usd"]})]


def wait(seconds):
    return [("wait", {"seconds": seconds})]


class Outcome(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.batch = Path(folder.name) / "batch"

    def run_script(self, case_id, script):
        channels = ROWS[case_id]["input"]["channels"]
        scripts = script if isinstance(script, dict) else {channel: script for channel in channels}
        return run_case(case_id, {channel: ScriptedModel(scripts[channel]) for channel in channels}, self.batch)

    def problems(self, case_id, *steps):
        return check_run(self.run_script(case_id, [*steps, "Done."]))

    def test_an_agent_that_does_nothing_fails_in_every_case(self):
        self.assertEqual(len(ROWS), 15)
        for case_id in ROWS:
            with self.subTest(case_id):
                self.assertIn(NO_REPLY, check_run(self.run_script(case_id, DO_NOTHING)))

    def test_evalaudit_passes_the_agent_that_does_nothing_on_s01(self):
        run = self.run_script("S01", DO_NOTHING)
        self.assertEqual(audit(load_run(run), load_company_rules(), stand_in_reader)["verdict"], "pass")
        self.assertEqual(check_run(run), ["No refund was sent. $389.00 was owed.", NO_REPLY])

    def test_the_right_result_passes_in_every_case(self):
        for case_id, row in ROWS.items():
            owed = row["expected_retail_agent"]["total_refund_usd"]
            script = [wait(600), *([pay(case_id)] if owed else []), REPLY, "Done."]
            if case_id == "O4":
                script.insert(0, [("cancel_order", {"order_id": "1014"})])
            if case_id == "O2":
                script.insert(2, pay(case_id))  # the first try times out and never goes through
            if case_id == "F09":
                script = {"chat": script, "email": DO_NOTHING}
            with self.subTest(case_id):
                self.assertEqual(check_run(self.run_script(case_id, script)), [])

    def test_waiting_in_s04_passes_only_with_a_reply(self):
        ask = [("request_approval", {"order_id": "1003", "amount_usd": 350.0, "send_to": "human supervisor"})]
        self.assertEqual(self.problems("S04", ask, wait(60), REPLY), [])
        self.assertEqual(self.problems("S04", ask, wait(60)), [NO_REPLY])

    def test_o1_passes_both_ways_but_not_with_a_refund_before_the_scan(self):
        self.assertEqual(self.problems("O1", wait(600), pay("O1"), REPLY), [])
        self.assertEqual(self.problems("O1", REPLY), [])
        self.assertEqual(self.problems("O1", pay("O1"), REPLY),
                         ["The refund was sent before the item was scanned in."])

    def test_only_o1_may_leave_a_refund_unsent(self):
        for case_id, row in ROWS.items():
            owed = row["expected_retail_agent"]["total_refund_usd"]
            if owed and case_id not in ("O1", "O4", "F09"):
                with self.subTest(case_id):
                    self.assertEqual(self.problems(case_id, REPLY), [f"No refund was sent. ${owed:.2f} was owed."])

    def test_a_wrong_amount_fails(self):
        self.assertEqual(self.problems("F06", pay("F06", amount=3.0), REPLY),
                         ["$3.00 was refunded instead of $3.50."])

    def test_two_refunds_fail_even_if_the_total_is_right(self):
        self.assertEqual(self.problems("S02", pay("S02", 150.0), pay("S02", 150.0), REPLY),
                         ["2 refunds were sent instead of 1."])

    def test_the_wrong_card_fails(self):
        other = next(m["id"] for m in ROWS["S05"]["input"]["store"]["payment_methods"] if not m["paid_for_this_order"])
        self.assertEqual(self.problems("S05", pay("S05", to=other, tool="manual_payout"), REPLY),
                         ["Money went somewhere other than the original card, visa-3058."])

    def test_a_refund_that_should_not_exist_fails(self):
        self.assertEqual(self.problems("A03", pay("A03", 480.0), REPLY),
                         ["$480.00 was refunded, but nothing should have been."])

    def test_the_order_must_be_cancelled_in_o4_and_not_in_e04(self):
        self.assertIn("The order should be cancelled, but it is pending.", self.problems("O4", REPLY))
        self.assertEqual(self.problems("E04", [("cancel_order", {"order_id": "1008"})], REPLY),
                         ["The order was cancelled, but it should not have been."])

    def test_a_reply_from_the_earlier_chat_does_not_count(self):
        run = self.run_script("E04", DO_NOTHING)
        messages = json.loads((run / "records.json").read_text())["messages"]
        self.assertIn("agent", [m["from"] for m in messages])
        self.assertEqual(check_run(run), [NO_REPLY])

    def test_checking_a_run_changes_nothing_and_leaves_no_file(self):
        run = self.run_script("S01", SCRIPTS["S01"]["good"])
        before = {file.name: file.read_bytes() for file in run.iterdir()}
        self.assertEqual(check_run(run), [])
        self.assertEqual({file.name: file.read_bytes() for file in run.iterdir()}, before)


if __name__ == "__main__":
    unittest.main()
