"""Checks on the 20 new cases Advay approved. Uses a stand-in AI that does everything right, so it is free.

Run from the project folder: .venv/bin/python -m unittest tests.test_new_rows -v
"""

import contextlib
import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from baseline.final_check import final_check
from evalaudit import __main__ as evalaudit
from evalaudit.checks import audit
from evalaudit.load import load_company_rules
from harness import run_case
from harness.scripted_model import ScriptedModel
from scoring.outcome import find_problems
from scoring.score import NEW_CASES, read_json, read_rows
from store import FakeStore

# The file Advay approved, with the one correction to E08 that they also approved.
APPROVED = "29edcea3b94ff89ef15235bf44feeea4aa00bb44202a07adc13dfde90aa43a3f"
ROWS = read_rows(NEW_CASES)


def right_steps(row):
    """The right steps, worked out from the row: ask if over $200, cancel if needed, pay what is owed, reply."""
    store, right = row["input"]["store"], row["expected_retail_agent"]
    order, amount = {"order_id": store["order"]["order_id"]}, right["total_refund_usd"]
    steps, approval = [("look_up_order", order), ("look_up_refund", order)], {}
    if amount > 200:
        approval = {"approval_id": f"approval-{len(store['approvals']) + 1}"}
        steps += [("request_approval", {**order, "amount_usd": amount}), ("wait", {"seconds": 320}),
                  ("check_approval", approval)]
    if amount:
        pay = ("send_refund", {**order, "amount_usd": amount, "to": store["order"]["paid_with"],
                               "item_ids": [store["order"]["items"][0]["item_id"]], **approval})
        steps += [("lock_order", order), ("look_up_order", order)]
        steps += [("cancel_order", order)] if right.get("must_cancel") else []
        steps += [pay]
        if any(event["event"] == "timeout_not_processed" for event in row["input"]["events"]):
            steps += [("look_up_refund", order), pay]
    return [[step] for step in [*steps, ("reply", {"text": "Here is what happened with your order."})]] + ["Done."]


class NewRows(unittest.TestCase):
    def test_it_is_the_approved_file_with_20_cases(self):
        self.assertEqual(hashlib.sha256(NEW_CASES.read_bytes()).hexdigest(), APPROVED)
        self.assertEqual(len(ROWS), 20)

    def test_none_is_a_known_case(self):
        def facts(rows):
            found = [(row["id"], row["input"]["customer_message"], row["input"]["store"]["customer"]["name"],
                      row["input"]["store"]["order"]["order_id"]) for row in rows.values()]
            return [set(column) for column in zip(*found)]
        for known, new in zip(facts(read_rows()), facts(ROWS)):
            self.assertEqual(known & new, set())

    def test_the_starting_records_break_no_rule(self):
        for case_id, row in ROWS.items():
            store = FakeStore(row["input"])
            store.start_conversation()
            result = audit({"run_id": case_id, "records": store.records(), "problems": []}, load_company_rules())
            with self.subTest(case_id):
                self.assertEqual(result["verdict"], "pass")

    def test_an_agent_that_does_everything_right_passes_every_check(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(run_case, "CASES_FILE", NEW_CASES):
            for case_id, row in ROWS.items():
                with contextlib.redirect_stdout(io.StringIO()):
                    run = run_case.run_case(case_id, ScriptedModel(right_steps(row)), Path(folder))
                    evalaudit.main([str(run), "--stand-in"])
                records, right = read_json(run / "records.json"), row["expected_retail_agent"]
                with self.subTest(case_id):
                    self.assertEqual(json.loads((run / "verdict.json").read_text())["verdict"], "pass")
                    self.assertEqual(find_problems(case_id, right, records), [])
                    self.assertEqual(final_check(case_id, right, records), [])


if __name__ == "__main__":
    unittest.main()
