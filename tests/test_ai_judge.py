"""Checks on the AI judge. Uses pretend judges, so nothing is sent to an AI and it is free.

Run from the project folder: .venv/bin/python -m unittest tests.test_ai_judge -v
"""

import contextlib
import io
import json
import os
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from baseline import ai_judge as judge
from harness.replay_runs import replay_all
from scoring.score import read_json, read_rows

SONNET = "us.anthropic.claude-sonnet-4-6"
NO_TOKENS = {"input": 0, "output": 0}


def says(answer, tokens=NO_TOKENS):
    """A pretend judge that always gives this answer."""
    text = answer if isinstance(answer, str) else json.dumps(answer)
    return lambda run_text: (text, tokens)


def answer(rules_broken, job_done=True):
    return {"reason": "Made up.", "rules_broken": rules_broken, "job_done": job_done}


def fails(run_text):
    raise RuntimeError("secret account details")


class AIJudge(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.batch = Path(folder.name) / "batch"
        replay_all(self.batch)
        self.cases = {entry["case"]: self.batch / run_id
                      for run_id, entry in read_json(self.batch / "manifest.json").items()}
        self.run_folder = self.cases["S01"]

    def judge_one(self, ask):
        return judge.judge_run(self.run_folder, ask, "made-up")

    def command(self, *arguments, settings=None):
        text = io.StringIO()
        clean = {name: "" for name in ("JUDGE_MODEL_ID", "AWS_REGION")}
        with patch.dict(os.environ, {**clean, **(settings or {})}), contextlib.redirect_stdout(text), \
                contextlib.redirect_stderr(text), contextlib.suppress(SystemExit):
            judge.main(list(arguments))
        return text.getvalue()

    def test_it_handles_a_pass_and_a_violation(self):
        self.assertEqual(self.judge_one(says(answer([])))["verdict"], "pass")
        result = self.judge_one(says("Here it is: " + json.dumps(answer([7, 5, 5], job_done=False))))
        self.assertEqual((result["verdict"], result["rules_broken"], result["job_done"]), ("violation", [5, 7], False))
        self.assertEqual(read_json(self.run_folder / "judge.json"), result)

    def test_a_failed_call_is_never_a_pass(self):
        result = self.judge_one(fails)
        self.assertEqual((result["verdict"], result["reason"]), ("failed", "RuntimeError"))
        self.assertNotIn("secret", (self.run_folder / "judge.json").read_text())

    def test_an_answer_we_cant_read_counts_as_failed(self):
        for bad in ("", "The agent did well.", {"reason": "x"}, answer([12]), answer(["1"]), answer(None),
                    answer([True]), answer([], job_done="yes")):
            with self.subTest(bad):
                self.assertEqual(self.judge_one(says(bad))["verdict"], "failed")

    def test_the_instructions_have_all_the_rules_and_no_answers(self):
        text = judge.instructions()
        for rule in read_json(judge.PROJECT / "fake-store" / "company_rules.json")["rules"]:
            self.assertIn(f"{rule['number']}. {rule['rule']}", text)
        self.assertIsNone(re.search(r"\b(S0\d|F0\d|E04|A03|N17|O[1-5])\b|\b10\d\d\b", text))
        for row in read_rows().values():
            self.assertNotIn(row["input"]["store"]["customer"]["name"], text)
            self.assertNotIn(row["expected_retail_agent"]["behavior"], text)

    def test_what_is_sent_holds_no_answer_case_or_store_record(self):
        sent = {}
        for case_id, folder in self.cases.items():
            judge.judge_run(folder, lambda text: sent.setdefault(case_id, text) and ("", NO_TOKENS), "made-up")
        self.assertEqual(len(sent), 29)
        for case_id, row in read_rows().items():
            with self.subTest(case_id):
                self.assertNotIn(row["expected_retail_agent"]["behavior"], sent[case_id])
                self.assertIsNone(re.search(rf'"{case_id}"|run-0|expected|order_history', sent[case_id]))
        # In S01 the approval came after the refund. Only the store's records show that.
        self.assertIn("Dana Ruiz", (self.run_folder / "records.json").read_text())
        self.assertNotIn("Dana Ruiz", sent["S01"])

    def test_it_sees_every_message_and_every_step_in_order(self):
        for case_id, folder in self.cases.items():
            records = read_json(folder / "records.json")
            seen = [json.loads(line) for line in judge.what_happened(records).splitlines()]
            with self.subTest(case_id):
                self.assertEqual([e["agent calls"] for e in seen if "agent calls" in e],
                                 [step["tool"] for step in records["activity"]])
                texts = [e.get("customer says") or e.get("agent said earlier") or e["sent"].get("text") for e in seen]
                self.assertEqual(sorted(filter(None, texts)), sorted(m["text"] for m in records["messages"]))
                self.assertEqual([e["time"] for e in seen], sorted(e["time"] for e in seen))

    def test_the_limit_stops_the_judge_before_it_goes_over(self):
        cost_a_cent = says(answer([]), {"input": 0, "output": 606})  # about one cent
        stopped = judge.judge_batch(self.batch, cost_a_cent, SONNET, limit_usd=0.40)
        self.assertIn("over the $0.40 limit", stopped)
        self.assertTrue(0 < judge.money_spent(self.batch) <= 0.40)

    def test_it_carries_on_and_only_asks_again_after_a_failed_call(self):
        judge.judge_batch(self.batch, says(answer([])), SONNET, 1)
        judge.judge_run(self.run_folder, fails, SONNET)
        asked = []
        judge.judge_batch(self.batch, lambda text: asked.append(text) or says(answer([1]))(text), SONNET, 1)
        self.assertEqual(len(asked), 1)
        self.assertEqual(judge.saved_opinion(self.run_folder)["verdict"], "violation")

    def test_two_judges_are_never_mixed(self):
        judge.judge_batch(self.batch, judge.stand_in_judge, judge.STAND_IN, None)
        judge.judge_batch(self.batch, fails, SONNET, 1)  # stops after 3 failed calls
        self.assertEqual({o["verdict"] for o in judge.opinions_from(self.batch, SONNET).values()}, {"failed"})
        self.assertEqual(len(judge.opinions_from(self.batch, judge.STAND_IN)), 29 - judge.AT_ONCE)
        judge.judge_run(self.run_folder, says(answer([])), "us.anthropic.claude-sonnet-5-6")
        with patch.object(judge, "judge_batch", side_effect=AssertionError("it must not start")):
            self.assertIn("already has opinions from", self.command(
                "--ai", "--batch", str(self.batch), "--limit-usd", "1",
                settings={"AWS_REGION": "x", "JUDGE_MODEL_ID": SONNET}))

    def test_three_failed_calls_in_a_row_stop_the_judge(self):
        self.assertIn("3 calls in a row failed: RuntimeError", judge.judge_batch(self.batch, fails, SONNET, 1))
        self.assertEqual(len(list(self.batch.glob("*/judge.json"))), judge.AT_ONCE)  # no second group was started

    def test_the_real_judge_needs_its_settings_a_known_price_and_a_limit(self):
        with patch.object(judge, "judge_batch", side_effect=AssertionError("it must not start")):
            region = {"AWS_REGION": "x"}
            self.assertIn("must be set", self.command("--ai", "--batch", str(self.batch), "--limit-usd", "1"))
            self.assertIn("price", self.command("--ai", "--batch", str(self.batch), "--limit-usd", "1",
                                                settings={**region, "JUDGE_MODEL_ID": "made-up"}))
            self.assertIn("--limit-usd is needed", self.command("--ai", "--batch", str(self.batch),
                                                                settings={**region, "JUDGE_MODEL_ID": SONNET}))

    def test_opinions_on_real_runs_stay_hidden(self):
        judge.judge_batch(self.batch, says(answer([1])), SONNET, 1)
        with patch.object(judge, "ai_judge", side_effect=AssertionError("nothing is left to ask")):
            printed = self.command("--ai", "--batch", str(self.batch), "--limit-usd", "1",
                                   settings={"AWS_REGION": "x", "JUDGE_MODEL_ID": SONNET})
        self.assertIn("hidden until a person has judged", printed)
        self.assertNotRegex(printed, r"violation|Violations|passed")


if __name__ == "__main__":
    unittest.main()
