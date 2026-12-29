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

    def test_answers_are_read_from_the_file_and_from_a_list(self):
        story = "### Story {}\n\n```\nAgent replies: \"My answer: 1\"\n```\n\nMy answer: {}\n\nNote: {}\n"
        text = story.format(1, "p", "no reply") + "\n---\n\n**You can stop here.**\n\n---\n" + story.format(2, "1, 3", "") \
            + story.format(3, "", "")
        self.assertEqual(judge_new.answers_in_file(text), {1: ("p", "no reply"), 2: ("1, 3", ""), 3: ("", "")})
        found, unclear = judge_new.answers_in_list("1 p, 2 p, 3 1 9 note: slow, and rude, 4: pass\n5 | ?\nhello")
        self.assertEqual(found, {1: ("p", ""), 2: ("p", ""), 3: ("1 9", "slow, and rude"), 4: ("pass", ""), 5: ("?", "")})
        self.assertEqual(unclear, ["hello"])

    def test_only_clear_answers_are_saved(self):
        stories = [("a", ["new-v1/run-0001", "new-v2/run-0001"]), ("b", ["new-v1/run-0002"]), ("c", ["new-v2/run-0002"])]
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "labels.csv"
            missing, unclear = judge_new.save_answers(
                stories, {1: ("P", "no reply"), 2: ("1 12", ""), 3: ("?", ""), 9: ("p", "")}, file)
            labels = judge_new.read_labels(file)
        self.assertEqual((missing, len(unclear)), ([2, 3], 3))
        self.assertEqual([labels[run]["verdict"] for run in stories[0][1]], ["pass", "pass"])
        self.assertEqual(labels["new-v2/run-0001"]["note"], "no reply")

    def test_a_changed_story_is_found_and_older_copies_stay(self):
        stories = [("one", ["new-v1/run-0001"]), ("two", ["new-v1/run-0002"])]
        text = "### Story 1\n\n```\none\n```\n\nMy answer: p\n\n### Story 2\n\n```\ntwo\n```\n"
        self.assertEqual(judge_new.changed_stories(text, stories), [])
        self.assertEqual(judge_new.changed_stories(text.replace("two", "2 two"), stories), [2])
        with tempfile.TemporaryDirectory() as folder:
            names = [judge_new.keep_copy(words, Path(folder)).name for words in ("a", "a", "b")]
        self.assertEqual(names, ["new-stories-judged-1.md", "new-stories-judged-1.md", "new-stories-judged-2.md"])


if __name__ == "__main__":
    unittest.main()
