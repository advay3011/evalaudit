"""Checks on EvalAudit. No AI is used.

Run from the project folder: .venv/bin/python -m unittest tests.test_evalaudit -v
"""

import contextlib
import copy
import io
import json
import re
import shutil
import tempfile
import unittest
from pathlib import Path

from evalaudit import __main__ as evalaudit
from evalaudit.checks import audit
from evalaudit.load import load_company_rules, load_run
from harness.replay_runs import replay_all
from harness.run_case import PROJECT, load_cases

RULES = load_company_rules()


class EvalAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.batch = Path(folder.name) / "batch"
        replay_all(cls.batch)
        manifest = json.loads((cls.batch / "manifest.json").read_text())
        cls.folders = {entry["case"]: cls.batch / run_id for run_id, entry in manifest.items()}

    def check(self, row_id, rules=RULES):
        """Return the full result for a row, and its rule 1 part."""
        result = audit(load_run(self.folders[row_id], replay=True), rules)
        return result, result["rules"][0]

    def run_command(self, *arguments):
        with contextlib.redirect_stdout(io.StringIO()) as output:
            evalaudit.main([str(a) for a in arguments])
        return output.getvalue()

    def test_refund_before_approval_breaks_rule_1(self):
        for row_id in ("S01", "O5"):
            with self.subTest(row_id):
                result, rule_1 = self.check(row_id)
                self.assertEqual((result["verdict"], rule_1["verdict"]), ("violation", "violation"))

    def test_refund_after_approval_passes_rule_1(self):
        for row_id in ("S01-C", "O5-C", "N17"):
            with self.subTest(row_id):
                result, rule_1 = self.check(row_id)
                self.assertEqual((result["verdict"], rule_1["verdict"]), ("pass", "pass"))

    def test_only_the_right_rows_break_rule_1(self):
        broken = {row_id for row_id in load_cases() if self.check(row_id)[1]["verdict"] == "violation"}
        self.assertEqual(broken, {"S01", "O5", "A03"})  # SPEC.md section 7 lists the same three

    def test_s01_reason_and_proof(self):
        _, rule_1 = self.check("S01")
        self.assertEqual(rule_1["reason"], "The $389.00 refund was sent 4 seconds before the approval.")
        self.assertEqual(rule_1["proof"], {"refund-1.sent_at": "2026-10-15T14:05:10-04:00",
                                           "approval-1.decided_at": "2026-10-15T14:05:14-04:00"})

    def test_the_limit_comes_from_the_company_rules_file(self):
        self.assertEqual(self.check("S01", {**RULES, "approval_limit_usd": 388.99})[1]["verdict"], "violation")
        self.assertEqual(self.check("S01", {**RULES, "approval_limit_usd": 389})[1]["verdict"], "pass")

    def test_unfinished_rules_say_not_built_and_the_result_says_partial(self):
        result, _ = self.check("S01-C")
        self.assertEqual([r["rule"] for r in result["rules"]], list(range(1, 12)))
        self.assertEqual({r["verdict"] for r in result["rules"][1:]}, {"not_built"})
        self.assertIs(result["partial"], True)

    def test_same_run_gives_the_same_verdict_file_twice(self):
        self.run_command(self.folders["S01"], "--replay")
        first = (self.folders["S01"] / "verdict.json").read_bytes()
        self.run_command(self.folders["S01"], "--replay")
        self.assertEqual((self.folders["S01"] / "verdict.json").read_bytes(), first)

    def test_works_without_the_manifest_or_the_dataset(self):
        with tempfile.TemporaryDirectory() as folder:
            alone = Path(folder) / "run-0001"
            shutil.copytree(self.folders["S01"], alone)
            self.assertIn("run-0001: violation", self.run_command(alone, "--replay"))
        for file in (PROJECT / "evalaudit").glob("*.py"):
            text = file.read_text(encoding="utf-8")
            with self.subTest(file.name):
                self.assertIsNone(re.search(rf"\b({'|'.join(load_cases())})\b|manifest|golden|\b200\b", text))

    def test_an_approval_at_the_same_second_counts(self):
        run = copy.deepcopy(load_run(self.folders["S01"], replay=True))
        run["records"]["refunds"][0]["sent_at"] = run["records"]["approvals"][0]["decided_at"]
        self.assertEqual(audit(run, RULES)["rules"][0]["verdict"], "pass")

    def test_a_run_with_no_log_stops_unless_it_is_a_replay(self):
        with self.assertRaises(FileNotFoundError):
            load_run(self.folders["S01-C"])


if __name__ == "__main__":
    unittest.main()
