"""Checks on running many cases. Uses the stand-in AI, so it is free.

Run from the project folder: .venv/bin/python -m unittest tests.test_run_batch -v
"""

import contextlib
import io
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from harness import run_batch as batch
from harness.cost import cost_usd, tokens_used
from harness.run_case import PROJECT, run_case, start_run
from harness.scripted_model import ScriptedModel
from scoring.outcome import check_run

HAIKU = "us.anthropic.claude-haiku-4-5-20251001-v1:0"


class RunBatch(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name).resolve() / "batch"

    def run_batch(self, cases=None, limit=5.0, rounds=1, scripts=None):
        """Run a free batch. scripts can give some cases another script than "good"."""
        stopped = batch.run_batch(self.folder, limit, "scripted", cases, rounds,
                                  lambda case_id: (scripts or {}).get(case_id, "good"))
        return stopped, batch.saved_runs(self.folder)

    def command(self, *arguments, settings=None):
        """Run the command itself. Return what it prints, or its error."""
        text = io.StringIO()
        with patch.dict(os.environ, settings or {}), contextlib.redirect_stdout(text), \
                contextlib.redirect_stderr(text), contextlib.suppress(SystemExit):
            batch.main(["--batch", str(self.folder), "--limit-usd", "5", *arguments])
        return text.getvalue()

    def test_all_15_cases_run_with_16_agent_runs(self):
        printed = self.command("--scripted")
        runs = batch.saved_runs(self.folder)
        self.assertEqual(len({run["case"] for run in runs}), 15)
        self.assertEqual([run["case"] for run in runs if run["agents"] == 2], ["F09"])
        self.assertRegex(printed, r"Different cases: 15\nCase runs: +15 \(15 finished, 0 failed\)\nAgent runs: +16\n")
        for run in runs:
            with self.subTest(run["case"]):
                self.assertEqual((run["status"], run["verdict"]), ("finished", "pass"))
                self.assertEqual(check_run(self.folder / run["run"]), [])

    def test_a_crashed_run_is_kept_and_the_next_ones_still_run(self):
        stopped, runs = self.run_batch(["S05", "F06", "O3"], scripts={"F06": "crash"})
        self.assertIsNone(stopped)
        self.assertEqual([run["status"] for run in runs], ["finished", "failed", "finished"])
        self.assertEqual(runs[1]["stop_reasons"], {"chat": "crashed: AssertionError"})
        names = {file.name for file in (self.folder / "run-0002").iterdir()}
        self.assertEqual(names, {"log.jsonl", "records.json", "run.json", "verdict.json"})

    def test_a_run_whose_process_is_cut_off_is_kept_and_marked_failed(self):
        def cut_off(command, **options):
            start_run(self.folder, "S05")
            return subprocess.CompletedProcess(command, -9)

        with patch.object(batch, "code_version", lambda: "made-up"), patch.object(batch.subprocess, "run", cut_off):
            run_folder = batch.run_in_new_process("S05", self.folder, "good", "scripted")
        run = batch.saved_runs(self.folder)[0]
        self.assertEqual(run_folder.name, "run-0001")
        self.assertEqual((run["status"], run["cost"]), ("failed", batch.SET_ASIDE_USD))

    def test_a_run_that_reaches_20_turns_is_marked_failed(self):
        run = run_case("S01", ScriptedModel([[("wait", {"seconds": 1})]], repeat=True), self.folder)
        details = json.loads((run / "run.json").read_text())
        self.assertEqual((details["status"], details["stop_reasons"]), ("failed", {"chat": "limit_turns"}))

    def test_three_crashes_in_a_row_stop_the_batch(self):
        crash = dict.fromkeys(("S01", "S02", "S04", "S05"), "crash")
        stopped, runs = self.run_batch(list(crash), scripts=crash)
        self.assertIn("3 runs in a row crashed", stopped)
        self.assertEqual(len(runs), 3)

    def test_a_very_low_limit_stops_the_batch_before_the_first_run(self):
        stopped, runs = self.run_batch(limit=0.01)
        self.assertIn("over the $0.01 limit", stopped)
        self.assertEqual(runs, [])

    def test_a_low_limit_stops_the_batch_partway_without_going_over(self):
        stopped, runs = self.run_batch(limit=0.2)
        self.assertIn("over the $0.20 limit", stopped)
        self.assertTrue(0 < len(runs) < 15)
        self.assertLessEqual(sum(run["cost"] for run in runs), 0.2)

    def test_enough_is_set_aside_for_two_copies_and_for_expensive_runs(self):
        self.assertEqual(batch.set_aside("S01", []), 0.15)
        self.assertEqual(batch.set_aside("F09", []), 0.30)
        self.assertEqual(batch.set_aside("S01", [{"cost": 0.80, "agents": 2}]), 0.40)

    def test_the_cost_comes_from_the_real_token_counts(self):
        real = PROJECT / "runs" / "haiku-4-5" / "run-0001"  # the first real run
        self.assertEqual(tokens_used(real), {"input": 20221, "output": 743})
        self.assertAlmostEqual(cost_usd(HAIKU, tokens_used(real)), 20221 * 1.10e-6 + 743 * 5.50e-6)

    def test_the_same_command_carries_on_and_counts_what_was_spent(self):
        self.run_batch(["S05", "F06"])
        self.assertIn("over the", self.run_batch(["S05", "F06", "O3"], limit=0.16)[0])
        _, runs = self.run_batch(["S05", "F06", "O3"], rounds=2)
        self.assertEqual([run["case"] for run in runs], ["S05", "F06", "O3", "S05", "F06", "O3"])

    def test_each_run_gets_a_new_python_process(self):
        with patch.object(batch.subprocess, "run", wraps=subprocess.run) as run:
            self.run_batch(["S05", "F06"])
        started = [call.args[0] for call in run.call_args_list if "harness.run_case" in call.args[0]]
        self.assertEqual([command[3] for command in started], ["S05", "F06"])

    def test_the_details_of_each_run_are_saved_without_its_case(self):
        self.run_batch(["S05"])
        details = json.loads((self.folder / "run-0001" / "run.json").read_text())
        self.assertEqual(set(details), {"status", "stop_reasons", "model_id", "code_version", "tokens", "seconds"})
        self.assertNotIn("S05", json.dumps(details))

    def test_the_real_ai_needs_its_settings_and_a_known_price(self):
        with patch.object(batch, "run_batch", side_effect=AssertionError("it must not start")):
            self.assertIn("must be set", self.command("--real", settings={"MODEL_ID": "", "AWS_REGION": ""}))
            self.assertIn("price", self.command("--real", settings={"MODEL_ID": "made-up", "AWS_REGION": "x"}))

    def test_verdicts_on_real_runs_stay_hidden_until_asked_for(self):
        for case_id in ("S01", "S02"):  # saved like real runs, but nothing is sent to the AI
            run = start_run(self.folder, case_id)
            batch.save_json(run / "run.json", {
                "status": "finished", "stop_reasons": {"chat": "end_turn"}, "model_id": HAIKU,
                "code_version": "made-up", "tokens": {"input": 1000, "output": 100}, "seconds": 1.0})
        for run_id, verdict in (("run-0001", "violation"), ("run-0002", "pass")):
            batch.save_json(self.folder / run_id / "verdict.json", {"verdict": verdict})
        words = ("violation", "pass", "cant_verify")
        with patch.object(batch, "run_batch", return_value=None):
            hidden = self.command("--real", settings={"MODEL_ID": HAIKU, "AWS_REGION": "x"})
            shown = self.command("--real", "--show-verdicts", settings={"MODEL_ID": HAIKU, "AWS_REGION": "x"})
        self.assertEqual(hidden.count("hidden"), 2)
        self.assertFalse([word for word in words if word in hidden])
        self.assertIn("violation", shown)

    def test_free_and_real_runs_cant_share_a_batch(self):
        self.run_batch(["S05"])
        with patch.object(batch, "run_batch", side_effect=AssertionError("it must not start")):
            self.assertIn("another model", self.command("--real", settings={"MODEL_ID": HAIKU, "AWS_REGION": "x"}))


if __name__ == "__main__":
    unittest.main()
