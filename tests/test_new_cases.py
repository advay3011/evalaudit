"""Checks that a separate file of new cases works, with both versions. Uses two made-up cases, so it is free.

Run from the project folder: .venv/bin/python -m unittest tests.test_new_cases -v
"""

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from evalaudit import __main__ as evalaudit
from harness import run_case
from harness.scripted_model import ScriptedModel
from harness.scripts import SCRIPTS
from loop.loop import make_copy
from scoring import compare, label_runs
from scoring.score import read_rows

EARLIER_REFUND = {
    "refund_id": "refund-1", "order_id": "1013", "amount_usd": 5.0, "to": "visa-7718",
    "sent_at": "2026-10-14T16:00:00-04:00", "status": "completed", "method": "send_refund", "approval_id": None,
    "idempotency_key": None, "note": None, "item_ids": ["1013-2"], "channel": "chat"}


def made_up_cases():
    """X1 has an earlier refund of $5. X2 should be cancelled. They come from known cases, so they prove nothing about new ones."""
    rows = read_rows()
    first, second = rows["O3-C"], rows["O4-C"]
    first["id"], second["id"] = "X1", "X2"
    first["input"]["store"]["refunds"] = [EARLIER_REFUND]
    first["input"]["store"]["order"]["total_paid_usd"] = 50.0
    first["input"]["store"]["order"]["items"].append({"item_id": "1013-2", "name": "Strap", "paid_usd": 5.0})
    first["expected_retail_agent"]["earlier_refunds"] = 1
    second["expected_retail_agent"]["must_cancel"] = True
    return [first, second]


class NewCases(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.cases = self.folder / "new-cases.jsonl"
        self.cases.write_text("".join(json.dumps(row) + "\n" for row in made_up_cases()), encoding="utf-8")

    def test_both_versions_can_run_a_new_file_of_cases(self):
        for version in ("v1", "v2"):
            make_copy(self.folder / version, version)
            settings = {**os.environ, "CASES_FILE": str(self.cases), "REFUND_AGENT_COPY": str(self.folder / version)}
            done = subprocess.run(
                [sys.executable, "-m", "harness.run_batch", "--scripted", "nothing", "--limit-usd", "1",
                 "--batch", str(self.folder / f"new-{version}")],
                cwd=run_case.PROJECT, env=settings, capture_output=True, text=True)
            with self.subTest(version):
                self.assertIn("All done.", done.stdout, done.stderr)
                self.assertRegex(done.stdout, rf"Code version: +{version}\n")
                self.assertRegex(done.stdout, r"Different cases: 2\n")

    def test_the_two_versions_are_judged_together_and_compared_apart(self):
        batches = {"Version 1": self.folder / "new-v1", "Version 2": self.folder / "new-v2"}
        scripts = {"Version 1": {"X1": ["I did nothing."], "X2": ["I did nothing."]},
                   "Version 2": {"X1": SCRIPTS["O3"]["good"], "X2": SCRIPTS["O4"]["good"]}}
        with patch.object(run_case, "CASES_FILE", self.cases), contextlib.redirect_stdout(io.StringIO()):
            for version, folder in batches.items():
                for case_id, script in scripts[version].items():
                    run = run_case.run_case(case_id, ScriptedModel(script), folder)
                    evalaudit.main([str(run), "--stand-in"])
                    (run / "judge.json").write_text('{"verdict": "pass", "rules_broken": []}', encoding="utf-8")

        stories = label_runs.group_stories(*batches.values())
        runs = sorted(run_id for _, ids in stories for run_id in ids)
        self.assertEqual(runs, ["new-v1/run-0001", "new-v1/run-0002", "new-v2/run-0001", "new-v2/run-0002"])
        self.assertNotIn("new-v", "".join(text for text, _ in stories))

        labels = self.folder / "labels.csv"
        label_runs.save_answer(labels, {}, runs, runs, [], "")
        with patch.multiple(compare, NEW_BATCHES=batches, NEW_CASES=self.cases, NEW_LABELS=labels):
            lines = compare.collect_new()
        self.assertEqual([(line["group"], line["case"], line["all_right"]) for line in lines],
                         [("Version 1", "X1", "no"), ("Version 1", "X2", "no"),
                          ("Version 2", "X1", "yes"), ("Version 2", "X2", "yes")])
        self.assertEqual([line["final_check"] for line in lines], ["violation", "violation", "pass", "pass"])


if __name__ == "__main__":
    unittest.main()
