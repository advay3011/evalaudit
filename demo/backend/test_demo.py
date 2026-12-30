"""Check that the demo shows exactly what the project's files say.

    ./database.sh start && .venv/bin/python -m unittest backend.test_demo
"""

import csv
import json
import sys
import unittest

from fastapi.testclient import TestClient

from backend import story
from backend.load_runs import PROJECT, load
from backend.main import app

sys.dont_write_bytecode = True  # leave no files in the frozen folders
sys.path.insert(0, str(PROJECT))
from harness.show_story import steps as frozen_steps  # noqa: E402


class DemoTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        load()
        cls.client = cls.enterClassContext(TestClient(app))
        with open(PROJECT / "results" / "comparison-new.csv", encoding="utf-8", newline="") as file:
            cls.results = list(csv.DictReader(file))

    def get(self, address):
        response = self.client.get(address)
        self.assertEqual(response.status_code, 200, address)
        return response.json()

    def test_every_run_has_the_saved_verdicts(self):
        self.assertEqual(len(self.results), 120)
        for row in self.results:
            found = self.get(f"/api/runs/{row['run_id']}/answers")
            for judge, name in (("person", "right"), ("ai_judge", "ai_judge"), ("evalaudit", "evalaudit")):
                answer = found["answers"][judge]
                self.assertEqual(answer["verdict"], row["right_answer" if name == "right" else name])
                self.assertEqual(answer["rules"], [int(n) for n in row[f"{name}_rules"].split()])
            self.assertEqual(found["answers"]["final_check"]["verdict"], row["final_check"])
            self.assertEqual(found["went_wrong"], row["wrong_for_customer"])
            self.assertEqual(len(found["checks"]), 11)

    def test_steps_are_in_the_same_order_as_the_frozen_story(self):
        for row in self.results:
            records = json.loads((PROJECT / "runs" / row["run_id"] / "records.json").read_text(encoding="utf-8"))
            # The demo shows approvals from before the chat under "before the chat", not as a step
            old = sum(bool(a["decided_at"]) and a["decided_at"] < story.chat_start(records) for a in records["approvals"])
            old += sum(c["at"] < story.chat_start(records) and c["status"] != "cancelled" for c in records["order_history"][1:])
            times = [line[:8] for line in frozen_steps(records)][old:]
            self.assertEqual([step["clock"] for step in self.get(f"/api/runs/{row['run_id']}")["steps"]], times, row["run_id"])

    def test_the_steps_do_not_give_the_answer_away(self):
        for row in self.results:
            run = self.get(f"/api/runs/{row['run_id']}")
            self.assertEqual(set(run), {"id", "customer_id", "version", "try", "before_chat", "name", "message", "item", "steps"})
        self.assertEqual(set(self.get("/api/customers")[0]), {"id", "name", "message", "item", "paid_usd"})
        self.assertEqual(set(self.get("/api/customers/N10/runs")[0]), {"id", "version", "try"})

    def test_totals_match_the_results_page(self):
        totals = self.get("/api/totals")
        self.assertEqual([(v["runs"], v["all_right"], v["no_rule_broken"], v["no_reply"]) for v in totals["versions"]],
                         [(60, 15, 51, 42), (60, 35, 55, 14)])
        self.assertEqual({c["judge"]: (c["caught"], c["bad_runs"], c["false_alarms"], c["good_runs"]) for c in totals["checkers"]},
                         {"final_check": (7, 14, 19, 106), "ai_judge": (13, 14, 3, 106), "evalaudit": (13, 14, 0, 106)})

    def test_each_customer_has_three_tries_with_each_version(self):
        customers = self.get("/api/customers")
        self.assertEqual(len(customers), 20)
        for customer in customers:
            runs = self.get(f"/api/customers/{customer['id']}/compare")["runs"]
            self.assertEqual([(r["version"], r["try"]) for r in runs], [(v, t) for v in (1, 2) for t in (1, 2, 3)])

    def test_a_wrong_address_says_so(self):
        for address in ("/api/runs/new-v2/run-9999", "/api/customers/X1/compare"):
            self.assertEqual(self.client.get(address).status_code, 404)


if __name__ == "__main__":
    unittest.main()
