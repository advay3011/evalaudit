"""Every number in the tables of results/RESULTS.md must match the saved runs."""

import re
import unittest

from baseline.ai_judge import PRACTICE_OPINIONS
from scoring.compare import NEW_BATCHES, collect, collect_new, count, live_answers, scripted_answers
from scoring.label_runs import LABELS, read_labels
from scoring.outcome import find_problems
from scoring.score import ORDER_OF_STEPS, ORIGINAL, PROJECT, read_json, read_rows

NAMES = {"final_check": "Final result check", "ai_judge": "AI judge", "evalaudit": "EvalAudit"}
NO_REPLY = "The customer never got a reply."


def of(lines, test):
    return f"{sum(map(test, lines))} of {len(lines)}"


class ResultsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = (PROJECT / "results" / "RESULTS.md").read_text(encoding="utf-8")
        cls.new = collect_new()

    def check_row(self, *cells):
        self.assertIn("| " + " | ".join(cells) + " |\n", self.text)

    def check_checkers(self, *groups):
        for checker, name in NAMES.items():
            numbers = [count(lines, checker) for lines in groups]
            self.check_row(name, *(n[key] for n in numbers for key in ("caught", "false alarms")))

    def test_new_cases(self):
        versions = [[line for line in self.new if line["group"] == version] for version in NEW_BATCHES]
        for name, test in {
            "Everything right": lambda line: line["right_answer"] == "pass" and not line["wrong_for_customer"],
            "Broke no rule": lambda line: line["right_answer"] == "pass",
            "Customer got no reply": lambda line: NO_REPLY in line["wrong_for_customer"],
        }.items():
            self.check_row(name, *(of(lines, test) for lines in versions))
        self.check_checkers(self.new)

    def test_which_rules_were_named(self):
        bad = [line for line in self.new if line["right_answer"] == "violation"]
        for checker, any_right, all_right in (("evalaudit", 13, 4), ("ai_judge", 12, 4)):
            pairs = [(set(line[f"{checker}_rules"]), set(line["right_rules"])) for line in bad]
            self.assertEqual((sum(bool(a & b) for a, b in pairs), sum(a == b for a, b in pairs)), (any_right, all_right))
        self.assertEqual((len(bad), len({line["case"] for line in bad})), (14, 5))
        self.assertIn("exactly the same rules in 4. For the AI judge it was 12 and 4.", self.text)

    def test_known_cases(self):
        def right(folder):
            rows, runs = read_rows(), read_json(folder / "manifest.json")
            return sum(read_json(folder / run / "verdict.json")["verdict"] == "pass" and not find_problems(
                entry["case"], rows[entry["case"]]["expected_retail_agent"], read_json(folder / run / "records.json"))
                for run, entry in runs.items())
        rounds = sum(right(PROJECT / "runs" / "loop-1" / f"round-{n:02d}") for n in (8, 9, 10))
        self.check_row("Everything right", f"{right(PROJECT / 'runs' / 'v1')} of 45", f"{rounds} of 45")

        folder = PROJECT / "runs" / "v1"
        lines = collect(folder, live_answers(read_json(folder / "manifest.json"), read_labels(LABELS)))
        self.check_checkers(*([line for line in lines if line["group"] == group] for group in (ORIGINAL, ORDER_OF_STEPS)))

    def test_practice_runs(self):
        folder = PROJECT / "runs" / "replays"
        lines = collect(folder, scripted_answers(read_json(folder / "manifest.json")), read_json(PRACTICE_OPINIONS))
        for group in (ORIGINAL, ORDER_OF_STEPS):
            self.check_checkers([line for line in lines if line["group"] == group])

    def test_it_is_easy_to_read(self):
        self.assertIsNone(re.search("[—–]", self.text))


if __name__ == "__main__":
    unittest.main()
