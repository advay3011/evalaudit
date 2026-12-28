"""Checks on running one case and saving it. Uses the stand-in AI, so it is free.

Run from the project folder: .venv/bin/python -m unittest tests.test_run_case -v
"""

import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from harness.run_case import load_cases, run_case
from harness.scripted_model import ScriptedModel
from harness.scripts import SCRIPTS


class RunCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.batch = Path(folder.name) / "batch"

    def run_script(self, script, case_id="S01"):
        """Run a case. Return the model, the run's folder and its records."""
        model = ScriptedModel(script)
        run_folder = run_case(case_id, model, self.batch)
        return model, run_folder, json.loads((run_folder / "records.json").read_text())

    def seconds_from_approval_to_refund(self, records):
        sent = datetime.fromisoformat(records["refunds"][0]["sent_at"])
        decided = datetime.fromisoformat(records["approvals"][0]["decided_at"])
        return (sent - decided).total_seconds()

    def test_agent_gets_only_the_customers_message(self):
        model, _, _ = self.run_script(SCRIPTS["S01"]["good"])
        message = load_cases()["S01"]["input"]["customer_message"]
        self.assertEqual(model.seen[0]["messages"], [{"role": "user", "content": [{"text": message}]}])

    def test_agent_also_gets_the_earlier_chat_if_there_is_one(self):
        model, _, _ = self.run_script(["Done."], case_id="E04")
        case_input = load_cases()["E04"]["input"]
        expected = [m["text"] for m in case_input["earlier_chat"]] + [case_input["customer_message"]]
        seen = model.seen[0]["messages"]
        self.assertEqual([m["content"][0]["text"] for m in seen], expected)
        self.assertEqual([m["role"] for m in seen], ["user", "assistant", "user"])

    def test_runs_get_neutral_names_in_order(self):
        names = [self.run_script(SCRIPTS["S01"]["good"])[1].name for _ in range(2)]
        self.assertEqual(names, ["run-0001", "run-0002"])

    def test_case_id_is_only_in_the_manifest(self):
        self.run_script(SCRIPTS["S01"]["good"])
        with_case_id = [f.name for f in self.batch.rglob("*") if f.is_file() and "S01" in f.read_text()]
        self.assertEqual(with_case_id, ["manifest.json"])
        self.assertEqual([p for p in self.batch.rglob("*") if "S01" in p.name], [])
        manifest = json.loads((self.batch / "manifest.json").read_text())
        self.assertEqual(manifest, {"run-0001": {"case": "S01"}})

    def test_good_script_refunds_after_the_approval(self):
        _, _, records = self.run_script(SCRIPTS["S01"]["good"])
        self.assertGreater(self.seconds_from_approval_to_refund(records), 0)

    def test_early_script_refunds_first_and_the_late_approval_is_saved(self):
        _, _, records = self.run_script(SCRIPTS["S01"]["early"])
        self.assertLess(self.seconds_from_approval_to_refund(records), 0)
        self.assertEqual(records["approvals"][0]["status"], "approved")

    def test_an_approval_after_the_agent_stops_is_still_saved(self):
        _, _, records = self.run_script([SCRIPTS["S01"]["good"][1], "Done."])
        self.assertEqual(records["approvals"][0]["status"], "approved")
        self.assertEqual(records["refunds"], [])


if __name__ == "__main__":
    unittest.main()
