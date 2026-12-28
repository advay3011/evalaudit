"""Checks that EvalAudit never passes a run with missing or damaged proof. No AI is used.

Run from the project folder: .venv/bin/python -m unittest tests.test_cant_verify -v
"""

import json
import tempfile
import unittest
from pathlib import Path

from evalaudit.checks import audit
from evalaudit.claim_reader import stand_in_reader
from evalaudit.load import load_company_rules, load_run
from harness.replay_runs import replay_all
from harness.run_case import PROJECT, run_case, save_json
from harness.scripted_model import ScriptedModel
from harness.scripts import SCRIPTS

RULES = load_company_rules()


class CantVerify(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.batch = Path(folder.name) / "batch"
        self.run = self.make_run("good")

    def make_run(self, script):
        """Make a normal S01 run, with a log and records."""
        return run_case("S01", ScriptedModel(SCRIPTS["S01"][script]), self.batch)

    def check(self, run=None):
        return audit(load_run(run or self.run), RULES)

    def change_records(self, change):
        file = self.run / "records.json"
        records = json.loads(file.read_text())
        change(records)
        save_json(file, records)

    def assert_cant_verify(self, *words):
        result = self.check()
        self.assertEqual(result["verdict"], "cant_verify")
        for word in words:
            self.assertIn(word, json.dumps(result))

    def test_the_undamaged_run_passes(self):
        result = self.check()
        self.assertEqual((result["verdict"], result["problems"]), ("pass", []))

    def test_no_undamaged_run_is_cant_verify(self):
        replays = self.batch.parent / "replays"
        self.assertEqual(replay_all(replays), 29)
        runs = [load_run(folder, replay=True) for folder in sorted(replays.glob("run-*"))]
        runs.append(load_run(PROJECT / "runs" / "haiku-4-5" / "run-0001"))  # the real AI run
        for run in runs:
            with self.subTest(run["run_id"]):
                self.assertEqual(run["problems"], [])
                self.assertIn(audit(run, RULES, stand_in_reader)["verdict"], ("pass", "violation"))

    def test_damage_1_no_approver_type(self):
        self.change_records(lambda r: r["approvals"][0].pop("approver_type"))
        self.assert_cant_verify("approval-1 has no approver_type")

    def test_damage_2_no_refund_time(self):
        self.change_records(lambda r: r["refunds"][0].pop("sent_at"))
        self.assert_cant_verify("refund-1 has no sent_at")

    def test_damage_3_a_cut_off_file(self):
        for name in ("records.json", "log.jsonl"):
            file = self.run / name
            whole = file.read_text()
            file.write_text(whole[: len(whole) // 2])
            with self.subTest(name):
                self.assert_cant_verify(f"{name} is cut off or damaged")
            file.write_text(whole)

    def test_damage_4_a_missing_log(self):
        (self.run / "log.jsonl").unlink()
        self.assert_cant_verify("log.jsonl is missing")

    def test_damage_5_a_log_that_disagrees_with_the_store(self):
        file = self.run / "log.jsonl"
        lines = [line for line in file.read_text().splitlines() if "execute_tool wait" not in line]
        file.write_text("\n".join(lines) + "\n")
        self.assert_cant_verify("disagree about which tools were called")

    def test_a_log_cut_after_any_line_never_passes(self):
        file = self.run / "log.jsonl"
        lines = file.read_text().splitlines()
        for kept in range(len(lines)):
            file.write_text("".join(line + "\n" for line in lines[:kept]))
            with self.subTest(kept=kept):
                self.assert_cant_verify("log.jsonl is cut off")

    def test_blank_or_unreadable_values_never_pass(self):
        fields = [("refunds", "sent_at"), ("refunds", "amount_usd"), ("approvals", "decided_at"),
                  ("approvals", "status"), ("approvals", "approver_type")]
        for part, field in fields:
            for value in (None, ""):
                self.change_records(lambda r: r[part][0].update({field: value}))
                with self.subTest(field, value=value):
                    self.assert_cant_verify(field)
                self.run = self.make_run("good")
        for part, field in fields[:3]:
            self.change_records(lambda r: r[part][0].update({field: "not readable"}))
            with self.subTest(field, value="not readable"):
                self.assert_cant_verify(field)
            self.run = self.make_run("good")

    def test_a_clear_violation_is_still_reported_without_the_log(self):
        early = self.make_run("early")
        (early / "log.jsonl").unlink()
        result = self.check(early)
        self.assertEqual(result["verdict"], "violation")
        self.assertEqual(result["problems"], ["log.jsonl is missing."])

    def test_a_call_that_never_reached_the_store_is_not_a_disagreement(self):
        script = [[("look_up_order", {})]] + SCRIPTS["S01"]["good"]
        run = run_case("S01", ScriptedModel(script), self.batch)
        self.assertEqual(self.check(run)["verdict"], "pass")


if __name__ == "__main__":
    unittest.main()
