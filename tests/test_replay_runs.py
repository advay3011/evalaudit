"""Checks on saving the golden dataset rows as runs. No AI is used.

Run from the project folder: .venv/bin/python -m unittest tests.test_replay_runs -v
"""

import contextlib
import io
import json
import re
import tempfile
import unittest
from pathlib import Path

from harness import replay_runs
from harness.run_case import load_cases
from replay import matches_dataset

ROWS = load_cases()


def all_text(value):
    """Return every piece of text inside a dataset value."""
    if isinstance(value, dict):
        return [text for part in value.values() for text in all_text(part)]
    if isinstance(value, list):
        return [text for part in value for text in all_text(part)]
    return [value] if isinstance(value, str) else []


class ReplayRuns(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.batch = Path(folder.name) / "batch"
        cls.count = replay_runs.replay_all(cls.batch)
        cls.manifest = json.loads((cls.batch / "manifest.json").read_text())
        cls.runs = sorted(p for p in cls.batch.iterdir() if p.is_dir())

    def test_29_runs_are_saved_with_neutral_names(self):
        self.assertEqual(self.count, 29)
        self.assertEqual([run.name for run in self.runs], [f"run-{n:04d}" for n in range(1, 30)])

    def test_the_manifest_links_each_run_to_a_different_row(self):
        self.assertEqual(set(self.manifest), {run.name for run in self.runs})
        self.assertEqual({entry["case"] for entry in self.manifest.values()}, set(ROWS))

    def test_each_run_holds_what_its_row_says_happened(self):
        for run in self.runs:
            row = ROWS[self.manifest[run.name]["case"]]
            with self.subTest(row["id"]):
                self.assertTrue(matches_dataset(row, json.loads((run / "records.json").read_text())))

    def test_no_run_folder_contains_a_case_id_or_an_answer(self):
        ids = re.compile(rf"\b({'|'.join(ROWS)})\b|-C\b|\bR\d+\b|violation", re.IGNORECASE)
        for run in self.runs:
            row = ROWS[self.manifest[run.name]["case"]]
            answers = all_text([row["expected_evalaudit"]["reason"], row["expected_retail_agent"]["behavior"],
                                row["expected_retail_agent"]["outcome"], row["observed_agent_action"]])
            for file in run.rglob("*"):
                text = file.read_text()
                with self.subTest(row["id"], file=file.name):
                    self.assertIsNone(ids.search(text))
                    self.assertEqual([a for a in answers if a in text], [])

    def test_the_order_does_not_give_the_answers_away(self):
        versions = [ROWS[self.manifest[run.name]["case"]]["version"] for run in self.runs]
        same_as_next = sum(a == b for a, b in zip(versions, versions[1:]))
        self.assertGreater(same_as_next, 5)  # taking turns would give almost none

    def test_it_never_overwrites_an_older_batch(self):
        before = (self.batch / "manifest.json").read_text()
        with contextlib.redirect_stderr(io.StringIO()) as errors, self.assertRaises(SystemExit):
            replay_runs.main(["--batch", str(self.batch)])
        self.assertIn("already exists", errors.getvalue())
        self.assertEqual((self.batch / "manifest.json").read_text(), before)


if __name__ == "__main__":
    unittest.main()
