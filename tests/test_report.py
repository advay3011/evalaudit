"""Checks on the failure report. Makes its own practice runs, so it is free.

Run from the project folder: .venv/bin/python -m unittest tests.test_report -v
"""

import contextlib
import io
import re
import tempfile
import unittest
from pathlib import Path

from evalaudit import __main__ as evalaudit
from evalaudit.load import load_company_rules
from harness.replay_runs import replay_all
from harness.run_case import run_case
from harness.scripted_model import ScriptedModel
from harness.scripts import DO_NOTHING, SCRIPTS
from loop.report import kind_of, write_report
from scoring.outcome import check_run, find_problems
from scoring.score import RULE_MAP, read_json, read_rows

CASE_ID = re.compile(r"\b(?:[SFEANO]\d{1,2}|[SFEANO]\d{1,2}-C)\b")


def words_in(value):
    """Every text inside a dataset entry."""
    if isinstance(value, dict):
        value = list(value.values())
    if isinstance(value, list):
        return [text for item in value for text in words_in(item)]
    return [value] if isinstance(value, str) else []


class Report(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.batch = Path(folder.name) / "batch"

    def run_script(self, case_id, script):
        run = run_case(case_id, {"chat": ScriptedModel(script)}, self.batch)
        self.check(run)
        return run

    def check(self, run, *options):
        with contextlib.redirect_stdout(io.StringIO()):
            evalaudit.main([str(run), "--stand-in", *options])

    def test_all_14_violations_get_a_report_without_the_answer(self):
        rows, rule_map, made = read_rows(), read_json(RULE_MAP), 0
        rules = "\n".join(f"{rule['number']}. {rule['rule']}" for rule in load_company_rules()["rules"])
        replay_all(self.batch)
        for run_id, entry in read_json(self.batch / "manifest.json").items():
            row, run = rows[entry["case"]], self.batch / run_id
            if row["expected_evalaudit"]["verdict"] != "violation":
                continue
            self.check(run, "--replay")
            text = write_report(run, check_run(run))
            made += 1
            with self.subTest(row["id"]):
                self.assertIn(rules, text)
                self.assertIn(f"- Broke rule {rule_map[row['id']]}. ", text)
                self.assertNotRegex(text, CASE_ID)
                self.assertNotRegex(text, r"(?i)was owed|instead of \$|golden|expected")
                own_words = text.replace(rules, "").lower()  # a rule and an answer can use the same words
                for answer in words_in([row["expected_retail_agent"], row["expected_evalaudit"], row["scenario"]]):
                    if len(answer.split()) > 3:  # shorter ones are ordinary words, such as "violation"
                        self.assertNotIn(answer.lower(), own_words)
        self.assertEqual(made, 14)

    def test_an_outcome_failure_says_only_its_kind(self):
        text = write_report(self.run_script("S01", DO_NOTHING), ["No refund was sent. $389.00 was owed."])
        self.assertIn("- Wrong result for the customer: No refund was sent.\n", text)
        self.assertNotIn("389", text)

    def test_every_outcome_message_has_a_kind(self):
        """Break the result in every way the outcome check knows, and read each message."""
        refund = {"amount_usd": 50.0, "to": "visa-1", "sent_at": "2026-01-01T10:00:00-04:00"}
        seen = set()
        for case_id, status in (("S01", "cancelled"), ("O4", "delivered")):
            for refunds in ([], [refund], [refund, refund], [{**refund, "amount_usd": 900.0}], [{**refund, "to": "x"}]):
                for owed in (0, 50.0, 100.0):
                    records = {"refunds": refunds, "activity": [], "return": {"scanned_at": None},
                               "order": {"status": status, "paid_with": "visa-1"}}
                    seen |= {kind_of(p) for p in find_problems(case_id, {"total_refund_usd": owed}, records)}
        self.assertEqual(seen, {
            "No refund was sent.", "Too much was refunded.", "Too little was refunded.", "Too many refunds were sent.",
            "The money went to the wrong card.", "The refund was sent too early.", "The order was not cancelled.",
            "The order was cancelled.", "The customer got no reply."})
        with self.assertRaises(ValueError) as stopped:
            kind_of("Something new: $389.00")
        self.assertNotIn("389", str(stopped.exception))

    def test_it_shows_text_the_agent_wrote_but_never_sent(self):
        sent, unsent = "Your refund is on its way.", "Hello Sam, all done."
        run = self.run_script("S01", [[("reply", {"text": sent})], unsent])
        text = write_report(run, ["The customer never got a reply."])
        before, after = text.split("## What the agent wrote at the end, outside its tools")
        self.assertIn(unsent, after)
        self.assertIn(sent, before)
        self.assertNotIn(unsent, before)

    def test_a_run_that_passed_gets_no_report(self):
        with self.assertRaisesRegex(ValueError, "This run passed"):
            write_report(self.run_script("S01", SCRIPTS["S01"]["good"]), [])

    def test_a_run_that_cant_be_verified_gets_no_report(self):
        run = self.run_script("S01", SCRIPTS["S01"]["good"])
        (run / "log.jsonl").unlink()
        self.check(run)
        with self.assertRaisesRegex(ValueError, "A person must look"):
            write_report(run, [])

    def test_making_a_report_changes_no_file(self):
        run = self.run_script("S01", SCRIPTS["S01"]["early"])
        before = {file.name: file.read_bytes() for file in run.iterdir()}
        write_report(run, [])
        self.assertEqual({file.name: file.read_bytes() for file in run.iterdir()}, before)


if __name__ == "__main__":
    unittest.main()
