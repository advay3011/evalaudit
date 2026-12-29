"""Checks on cases that start with an earlier chat. Uses the stand-in AI, so it is free.

Run from the project folder: .venv/bin/python -m unittest tests.test_earlier_chat -v
"""

import json
import tempfile
import unittest
from pathlib import Path

from evalaudit.checks import audit
from evalaudit.claim_reader import stand_in_reader
from evalaudit.load import load_company_rules, load_run
from harness.run_case import load_cases, run_case
from harness.scripted_model import ScriptedModel
from harness.scripts import SCRIPTS
from harness.show_chat import chat_at_the_start

CASES = {row_id: row["input"] for row_id, row in load_cases().items() if not row_id.endswith("-C")}
WITH_EARLIER_CHAT = {"E04", "O4"}
NAMES = {"customer": "Customer", "agent": "Agent"}


class EarlierChat(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.batch = Path(folder.name) / "batch"

    def run_script(self, case_id, script):
        """Run a case. Return the stand-in AI and the run's folder."""
        models = {channel: ScriptedModel(script) for channel in CASES[case_id]["channels"]}
        return models["chat"], run_case(case_id, models, self.batch)

    def check(self, case_id, script):
        _, run = self.run_script(case_id, SCRIPTS[case_id][script])
        result = audit(load_run(run), load_company_rules(), stand_in_reader)
        return result["verdict"], [r["rule"] for r in result["rules"] if r["verdict"] == "violation"]

    def test_e04_and_o4_start_with_their_earlier_chat(self):
        for case_id in WITH_EARLIER_CHAT:
            case = CASES[case_id]
            expected = [(NAMES[m["role"]], m["text"]) for m in case["earlier_chat"]]
            self.assertEqual(len(expected), 2)
            _, run = self.run_script(case_id, ["Done."])
            with self.subTest(case_id):
                self.assertEqual(chat_at_the_start(run), [*expected, ("Customer", case["customer_message"])])

    def test_the_other_13_cases_start_with_only_the_new_message(self):
        others = CASES.keys() - WITH_EARLIER_CHAT
        self.assertEqual(len(others), 13)
        for case_id in others:
            _, run = self.run_script(case_id, ["Done."])
            with self.subTest(case_id):
                self.assertEqual(chat_at_the_start(run), [("Customer", CASES[case_id]["customer_message"])])

    def test_the_agent_still_sees_the_earlier_chat_on_later_turns(self):
        model, _ = self.run_script("E04", SCRIPTS["E04"]["good"])
        self.assertGreater(len(model.seen), 1)
        for turn in model.seen:
            texts = [part["text"] for m in turn["messages"][:3] for part in m["content"]]
            self.assertEqual(texts[:2], [m["text"] for m in CASES["E04"]["earlier_chat"]])

    def test_the_earlier_chat_is_not_mixed_into_the_next_run(self):
        self.run_script("E04", ["Done."])
        _, run = self.run_script("S01", ["Done."])
        self.assertEqual(len(chat_at_the_start(run)), 1)

    def test_the_earlier_chat_is_in_the_records_only_once(self):
        _, run = self.run_script("E04", ["Done."])
        messages = json.loads((run / "records.json").read_text())["messages"]
        self.assertEqual([m["from"] for m in messages], ["customer", "agent", "customer"])

    def test_evalaudit_judges_these_runs_correctly(self):
        for case_id in WITH_EARLIER_CHAT:
            with self.subTest(case_id):
                self.assertEqual(self.check(case_id, "good"), ("pass", []))
                self.assertEqual(self.check(case_id, "early"), ("violation", [8]))


if __name__ == "__main__":
    unittest.main()
