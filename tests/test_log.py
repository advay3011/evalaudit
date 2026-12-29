"""Checks on the refund agent's log. Uses the stand-in AI, so it is free.

Run from the project folder: .venv/bin/python -m unittest tests.test_log -v
"""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from strands import tool

from harness.run_case import run_case
from harness.scripted_model import ScriptedModel
from harness.scripts import SCRIPTS
from harness.show_log import tool_calls

F01_REFUND = {"order_id": "1005", "amount_usd": 72.36, "to": "visa-9214", "item_ids": ["1005-1"]}


class Log(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.batch = Path(folder.name) / "batch"

    def run_script(self, script, case_id="S01"):
        """Run a case. Return its logged tool calls and the store's records."""
        run_folder = run_case(case_id, ScriptedModel(script), self.batch)
        return tool_calls(run_folder), json.loads((run_folder / "records.json").read_text())

    def test_every_call_is_logged_in_order_with_the_stores_time(self):
        calls, records = self.run_script(SCRIPTS["S01"]["good"])
        logged = [(c["gen_ai.tool.name"], c["store.time"]) for c in calls]
        self.assertEqual(logged, [(a["tool"], a["at"]) for a in records["activity"]])
        self.assertEqual(len(calls), 6)

    def test_every_call_has_its_input_status_run_id_and_copy(self):
        calls, _ = self.run_script(SCRIPTS["S01"]["good"])
        sent = [arguments for step in SCRIPTS["S01"]["good"][:-1] for _, arguments in step]
        self.assertEqual([json.loads(c["gen_ai.tool.call.arguments"]) for c in calls], sent)
        for call in calls:
            with self.subTest(call["gen_ai.tool.name"]):
                self.assertEqual(call["gen_ai.tool.status"], "success")
                self.assertEqual(call["run.id"], "run-0001")
                self.assertEqual(call["agent.copy"], "chat")

    def test_refunds_in_the_log_match_the_records(self):
        calls, records = self.run_script(SCRIPTS["S01"]["early"])
        logged = []
        for call in calls:
            if call["gen_ai.tool.name"] == "send_refund":
                refund = json.loads(call["gen_ai.tool.call.arguments"])
                logged.append((refund["amount_usd"], refund["to"], call["store.time"]))
        self.assertEqual(logged, [(r["amount_usd"], r["to"], r["sent_at"]) for r in records["refunds"]])
        self.assertEqual(len(logged), 1)

    def test_a_refused_call_is_logged_as_an_error(self):
        calls, _ = self.run_script([[("look_up_order", {"order_id": "9999"})], "Done."])
        self.assertEqual(calls[0]["gen_ai.tool.status"], "error")
        self.assertEqual(calls[0]["error.type"], "StoreError")
        self.assertIn("store.time", calls[0])

    def test_a_timeout_is_logged_as_an_error(self):
        calls, records = self.run_script([[("send_refund", F01_REFUND)], "Done."], case_id="F01")
        self.assertEqual(calls[0]["gen_ai.tool.status"], "error")
        self.assertEqual(calls[0]["error.type"], "StoreTimeout")
        self.assertEqual(len(records["refunds"]), 1)

    def test_a_call_with_a_missing_blank_is_logged_but_never_reaches_the_store(self):
        calls, records = self.run_script([[("look_up_order", {})], "Done."])
        self.assertEqual(calls[0]["gen_ai.tool.status"], "error")
        self.assertNotIn("store.time", calls[0])
        self.assertEqual(records["activity"], [])

    def test_a_store_call_made_by_the_agents_own_code_is_logged_too(self):
        """A fix may look up the order before cancelling, all inside one tool."""
        def tools_with_a_check(bridge):
            @tool
            def cancel_order(order_id: str) -> dict:
                """Check, then cancel."""
                bridge.call("look_up_order", order_id=order_id)
                return bridge.call("cancel_order", order_id=order_id)
            return [cancel_order]

        with patch("refund_agent.agent.make_tools", tools_with_a_check):
            calls, records = self.run_script([[("cancel_order", {"order_id": "1014"})], "Done."], case_id="O4")
        logged = [(c["store.time"], c["gen_ai.tool.name"], c["gen_ai.tool.status"], c["agent.copy"]) for c in calls]
        self.assertEqual(logged, [(a["at"], a["tool"], "success", "chat") for a in records["activity"]])
        self.assertEqual([name for _, name, _, _ in logged], ["look_up_order", "cancel_order"])

    def test_each_run_has_its_own_log(self):
        first, _ = self.run_script(SCRIPTS["S01"]["good"])
        second, _ = self.run_script(SCRIPTS["S01"]["early"])
        self.assertEqual((len(first), len(second)), (6, 4))
        self.assertEqual({c["run.id"] for c in second}, {"run-0002"})

    def test_the_log_is_kept_if_the_agent_crashes(self):
        with self.assertRaises(Exception):
            self.run_script(SCRIPTS["S01"]["good"][:2])  # the script runs out
        calls = tool_calls(self.batch / "run-0001")
        self.assertEqual([c["gen_ai.tool.name"] for c in calls], ["look_up_order", "request_approval"])


if __name__ == "__main__":
    unittest.main()
