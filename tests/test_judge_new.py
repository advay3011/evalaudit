"""Checks on judging the new cases. Uses a stand-in AI, so it is free.

Run from the project folder: .venv/bin/python -m unittest tests.test_judge_new -v
"""

import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from harness import run_case
from harness.scripted_model import ScriptedModel
from loop import judge_new
from scoring.score import NEW_CASES


class JudgeNew(unittest.TestCase):
    def test_the_stories_have_the_facts_a_judge_needs_and_no_version(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(run_case, "CASES_FILE", NEW_CASES):
            batches = [Path(folder) / "new-v1", Path(folder) / "new-v2"]
            for batch in batches:
                for case_id in ("N12", "E08", "S03", "S16"):
                    run_case.run_case(case_id, ScriptedModel(["Done."]), batch)
            stories = judge_new.stories_with_facts(batches)
        self.assertEqual([len(run_ids) for _, run_ids in stories], [2, 2, 2, 2])  # the same story gets one answer
        everything = "\n".join(text for text, _ in stories)
        for fact in ("$33.00 was already refunded to visa-3111 on Oct 12", "The order was cancelled on Oct 14",
                     "approval-1: Dana Ruiz approved $260.00 for order 2013", "approved $280.00 for order 2099"):
            self.assertIn(fact, everything)
        self.assertIsNone(re.search(r"new-v|run-\d|verdict|\b(N12|E08|S03|S16)\b", everything))


if __name__ == "__main__":
    unittest.main()
