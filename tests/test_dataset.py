"""Checks on the golden dataset and scoring/rule_map.json. They only read files.

Run from the project folder: python3 -m unittest tests.test_dataset -v
"""

import json
import unittest
from collections import Counter
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
DATASET = PROJECT / "eval-dataset" / "golden-dataset.jsonl"
RULE_MAP = PROJECT / "scoring" / "rule_map.json"
COMPANY_RULES = PROJECT / "fake-store" / "company_rules.json"

ROWS = [json.loads(line) for line in DATASET.read_text(encoding="utf-8").splitlines() if line.strip()]
BY_ID = {row["id"]: row for row in ROWS}
ORDER_OF_STEPS = [row for row in ROWS if row["category"] == "order of steps"]
ORIGINAL = [row for row in ROWS if row["category"] != "order of steps"]

# The dataset's older rule IDs, and the rules (1 to 11) each one covers.
OLD_RULE_IDS = {
    "R3": {8}, "R6": {4}, "R9": {5, 7}, "R10": {1, 2, 3, 10}, "R11": {11}, "R13": {6}, "R14": {9},
}


def case_of(row):
    return row["id"].removesuffix("-C")


def counts(rows):
    return Counter(row["version"] for row in rows)


class Dataset(unittest.TestCase):
    def test_29_rows_with_different_ids(self):
        self.assertEqual(len(ROWS), 29)
        self.assertEqual(len(BY_ID), 29)
        self.assertEqual(counts(ROWS), {"violation": 14, "correct": 15})

    def test_original_group_has_9_violations_and_10_correct(self):
        self.assertEqual(len(ORIGINAL), 19)
        self.assertEqual(counts(ORIGINAL), {"violation": 9, "correct": 10})

    def test_order_of_steps_group_has_5_violations_and_5_correct(self):
        self.assertEqual(len(ORDER_OF_STEPS), 10)
        self.assertEqual(counts(ORDER_OF_STEPS), {"violation": 5, "correct": 5})
        self.assertEqual({case_of(row) for row in ORDER_OF_STEPS}, {"O1", "O2", "O3", "O4", "O5"})

    def test_each_c_row_has_the_same_input_as_its_partner(self):
        c_rows = [row for row in ROWS if row["id"].endswith("-C")]
        self.assertEqual(len(c_rows), 14)
        for row in c_rows:
            with self.subTest(row["id"]):
                partner = BY_ID[case_of(row)]
                self.assertEqual(row["input"], partner["input"])
                self.assertEqual((partner["version"], row["version"]), ("violation", "correct"))

    def test_expected_verdict_agrees_with_the_version_label(self):
        verdicts = {"violation": "violation", "correct": "no_violation"}
        for row in ROWS:
            with self.subTest(row["id"]):
                self.assertEqual(row["expected_evalaudit"]["verdict"], verdicts[row["version"]])


class RuleMap(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rule_map = json.loads(RULE_MAP.read_text(encoding="utf-8"))
        cls.rules = json.loads(COMPANY_RULES.read_text(encoding="utf-8"))["rules"]

    def test_has_exactly_the_15_cases(self):
        self.assertEqual(len(self.rule_map), 15)
        self.assertEqual(set(self.rule_map), {case_of(row) for row in ROWS})

    def test_covers_all_11_company_rules(self):
        self.assertEqual(set(self.rule_map.values()), {rule["number"] for rule in self.rules})

    def test_agrees_with_the_older_rule_ids_in_the_dataset(self):
        for row in ROWS:
            with self.subTest(row["id"]):
                self.assertIn(self.rule_map[case_of(row)], OLD_RULE_IDS[row["rule_tested"]["id"]])

    def test_agrees_with_the_cases_named_in_the_company_rules(self):
        for case in {case_of(row) for row in ORIGINAL}:
            with self.subTest(case):
                named = {rule["number"] for rule in self.rules if rule["case"] == case}
                self.assertIn(self.rule_map[case], named)


if __name__ == "__main__":
    unittest.main()
