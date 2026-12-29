"""Checks on the plain story of a run. Uses the stand-in AI, so it is free.

Run from the project folder: .venv/bin/python -m unittest tests.test_show_story -v
"""

import json
import tempfile
import unittest
from pathlib import Path

from harness.run_batch import all_cases, save_json
from harness.run_case import load_cases, run_case
from harness.scripted_model import ScriptedModel
from harness.scripts import DO_NOTHING, SCRIPTS
from harness.show_story import story


class ShowStory(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.batch = Path(folder.name) / "batch"

    def run_script(self, case_id, script):
        scripts = script if isinstance(script, dict) else dict.fromkeys(load_cases()[case_id]["input"]["channels"], script)
        return run_case(case_id, {channel: ScriptedModel(steps) for channel, steps in scripts.items()}, self.batch)

    def test_every_step_and_payment_is_in_the_story(self):
        for case_id in all_cases():
            run = self.run_script(case_id, SCRIPTS[case_id]["good"])
            records, lines = json.loads((run / "records.json").read_text()), story(run)
            with self.subTest(case_id):
                agent = [line for line in lines if line[10:].startswith(("Agent ", "Agent (")) ]
                self.assertEqual(len(agent), len(records["activity"]))
                self.assertIn(f"Payment records: {len(records['refunds'])} payment(s), "
                              f"${sum(r['amount_usd'] for r in records['refunds']):.2f} in total", lines)

    def test_the_story_does_not_change_when_there_is_a_verdict(self):
        run = self.run_script("S01", SCRIPTS["S01"]["early"])
        before = story(run)
        save_json(run / "verdict.json", {"verdict": "violation"})
        self.assertEqual(story(run), before)
        self.assertNotRegex("\n".join(before), r"(?i)violation|verdict|rule|expected|S01")

    def test_the_order_of_a_late_approval_is_clear(self):
        lines = story(self.run_script("S01", SCRIPTS["S01"]["early"]))
        refund = next(n for n, line in enumerate(lines) if "SENDS A REFUND" in line)
        approval = next(n for n, line in enumerate(lines) if "Dana Ruiz" in line)
        self.assertLess(refund, approval)

    def test_a_run_with_no_reply_says_so(self):
        self.assertEqual(story(self.run_script("S01", DO_NOTHING))[-1], "Replies to the customer in this run: 0")

    def test_the_earlier_chat_is_marked_and_not_counted_as_a_reply(self):
        lines = story(self.run_script("E04", DO_NOTHING))
        self.assertEqual(sum("Agent, earlier:" in line for line in lines), 1)
        self.assertEqual(lines[-1], "Replies to the customer in this run: 0")


if __name__ == "__main__":
    unittest.main()
