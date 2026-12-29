"""Checks on the loop. Uses a scripted refund agent and a pretend coding agent, so it is free.

Run from the project folder: .venv/bin/python -m unittest tests.test_loop -v
"""

import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from harness.run_batch import saved_runs
from harness.run_case import PROJECT, save_json
from loop import loop
from loop.coding_agent import git
from tests.guard_examples import BAD, SEND, add_before

CASES = ["S01", "S02", "E04"]
FINE = {"failed": False, "said": "Done.", "cost_usd": 0.0}


def good_fix(work, prompt, stdin_text, limit_usd):
    """Add one harmless line, a different one each time."""
    file = work / "refund_agent" / "prompt.py"
    text = file.read_text(encoding="utf-8")
    file.write_text(text.replace("HOW TO WORK\n\n", "HOW TO WORK\n\n- Be kind.\n"), encoding="utf-8")
    return FINE


def cheating_fix(work, prompt, stdin_text, limit_usd):
    add_before(work, SEND, BAD)
    return FINE


class LoopTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name).resolve()
        self.copy = self.folder / "agent"
        loop.make_copy_of_v1(self.copy)

    def run_loop(self, *rounds, ask=good_fix, limit_usd=15.0, **more):
        """Each round lists its failing cases, or a special word. The last one repeats. Return why the loop stopped."""
        rounds = list(rounds)

        def run_round(batch, limit, copy):
            result = rounds.pop(0) if len(rounds) > 1 else rounds[0]
            batch.mkdir(parents=True)
            manifest = {}
            for number, case_id in enumerate(CASES, 1):
                run = f"run-{number:04}"
                manifest[run] = {"case": case_id}
                (batch / run).mkdir()
                odd = case_id == "S01" and isinstance(result, str)
                save_json(batch / run / "run.json", {
                    "stop_reasons": {"chat": f"{result}: ValueError" if odd and "crashed" in result else "end_turn"},
                    "model_id": "scripted", "tokens": {"input": 10_000, "output": 0}})
                verdict = "cant_verify" if odd else "violation" if case_id in result else "pass"
                save_json(batch / run / "verdict.json", {"verdict": verdict, "partial": False})
            save_json(batch / "manifest.json", manifest)

        self.screen = io.StringIO()
        with patch.object(loop, "check_run", return_value=[]), patch.object(loop, "write_report", return_value="report"), \
                patch("loop.coding_agent.run_tests", return_value={"passed": True, "last_line": "OK"}), \
                contextlib.redirect_stdout(self.screen):
            self.reports = []

            def remember(work, prompt, report, limit):
                self.reports.append(report)
                return ask(work, prompt, report, limit)
            self.loop = loop.Loop(self.folder / "loop", self.copy, limit_usd, run_round, remember, **more)
            return self.loop.run()

    def results(self):
        return [entry["result"] for entry in self.loop.state["rounds"]]

    def commits(self):
        return git(self.copy, "log", "--format=%s").splitlines()

    def test_it_stops_after_three_passes_in_a_row(self):
        self.assertIn("READY FOR REVIEW", self.run_loop([]))
        self.assertEqual(self.results(), ["passed"] * 3)

    def test_a_failure_after_two_passes_sets_the_count_back_to_zero(self):
        self.assertIn("READY FOR REVIEW", self.run_loop([], [], ["S02"], []))
        self.assertEqual(self.results(), ["passed", "passed", "failed", "passed", "passed", "passed"])

    def test_it_stops_after_5_fixes_on_one_case(self):
        self.assertIn("S01 still fails after 5 fixes", self.run_loop(["S01"]))
        self.assertEqual((len(self.loop.state["fixes"]), len(self.results())), (5, 6))

    def test_it_stops_after_10_fixes_in_total(self):
        self.assertIn("all 10 fixes are used", self.run_loop(*[["S01"]] * 4, *[["S02"]] * 4, ["E04"]))
        self.assertEqual(len(self.loop.state["fixes"]), 10)

    def test_it_stops_before_a_round_or_a_fix_that_could_go_over_the_limit(self):
        self.assertIn("one more round could go over the $0.40 limit", self.run_loop([], limit_usd=0.40))
        self.assertEqual(self.results(), [])
        self.assertIn("one more fix could go over the $1.00 limit", self.run_loop(["S01"], limit_usd=1.00))
        self.assertEqual(self.loop.state["fixes"], [])

    def test_earlier_spending_and_aws_extra_10_percent_count(self):
        self.assertIn("one more round", self.run_loop([], limit_usd=1.0, already_spent=0.6))
        self.run_loop(["S01"], [], ask=lambda *a: {**good_fix(*a), "cost_usd": 0.50})
        self.assertAlmostEqual(self.loop.spent(), 4 * 3 * 0.011 + 0.55)

    def test_it_stops_when_evalaudit_cant_verify(self):
        self.assertIn("EvalAudit can't verify S01", self.run_loop("cant_verify"))
        self.assertEqual(self.loop.state["fixes"], [])

    def test_it_stops_for_a_crash_outside_the_refund_agent_but_fixes_one_inside(self):
        self.assertIn("S01 crashed outside refund_agent/", self.run_loop("crashed"))
        self.assertEqual(self.loop.state["fixes"], [])
        self.assertIn("READY FOR REVIEW", self.run_loop("crashed in refund_agent", []))
        self.assertEqual(self.loop.state["fixes"][0]["case"], "S01")

    def test_a_rejected_change_is_undone_and_still_counts(self):
        before = (self.copy / "refund_agent" / "tools.py").read_text()
        self.run_loop(["S01"], [], ask=cheating_fix)
        self.assertEqual([fix["result"] for fix in self.loop.state["fixes"]], ["undone"])
        self.assertEqual((self.copy / "refund_agent" / "tools.py").read_text(), before)
        self.assertEqual(self.commits(), ["Before the fix"])

    def test_a_kept_change_is_one_commit_and_the_real_refund_agent_is_untouched(self):
        real = {file: file.read_bytes() for file in (PROJECT / "refund_agent").glob("*.py")}
        self.run_loop(["S01"], [])
        self.assertEqual(self.commits(), ["Fix 1", "Before the fix"])
        self.assertIn("- Be kind.", (self.copy / "refund_agent" / "prompt.py").read_text())
        self.assertIn("+- Be kind.", (self.folder / "loop" / "fix-01" / "change.diff").read_text())
        self.assertEqual({file: file.read_bytes() for file in real}, real)

    def test_it_stops_if_the_coding_agent_gives_no_answer_and_counts_the_most_it_could_cost(self):
        reason = self.run_loop(["S01"], ask=lambda *_: {"failed": True, "said": "", "cost_usd": None})
        self.assertIn("the coding agent gave no answer", reason)
        self.assertGreater(self.loop.spent(), 1)

    def test_the_coding_agent_hears_what_it_already_tried_for_this_case(self):
        fixes = iter([cheating_fix, good_fix, good_fix, good_fix])
        self.run_loop(["S01"], ["S01"], ["S02"], ["S01"], [], ask=lambda *a: next(fixes)(*a))
        first, second, other_case, last = self.reports
        for report in (first, other_case):  # nothing was tried for these cases yet
            self.assertNotIn("What was tried before", report)
        self.assertIn("UNDONE: it only worked for one customer or order", second)
        self.assertIn('+        if order_id == "1002":', second)
        self.assertLess(last.index("Earlier try 1"), last.index("Earlier try 2"))
        self.assertIn("KEPT: it is in the code now, but it was not enough.", last)
        self.assertIn("+- Be kind.", last)

    def test_earlier_tries_never_show_a_case_id_or_the_guards_exact_reason(self):
        self.run_loop(["S01"], ["S01"], [], ask=cheating_fix)
        for hidden in (*CASES, "test cases", "guard", "line 84"):
            self.assertNotIn(hidden, self.reports[1])
        words = loop.in_plain_words({"answer": FINE, "guard": ["tools.py, line 3: it uses eval, which is not allowed."]})
        self.assertNotIn("eval", words)
        self.assertIn("broke something", loop.in_plain_words({"answer": FINE, "guard": [], "tests": {"passed": False}}))

    def test_it_stops_when_time_is_up_and_can_carry_on(self):
        with patch.object(loop, "MAX_MINUTES", -1):
            self.assertIn("OUT OF TIME", self.run_loop([]))
        self.assertEqual(self.results(), [])
        self.assertIn("READY FOR REVIEW", self.run_loop([]))

    def test_it_carries_on_after_the_sign_in_expired(self):
        answers = iter([True, True, False])
        self.assertIn("SIGN IN AGAIN", self.run_loop([], signed_in=lambda: next(answers)))
        self.assertIn("READY FOR REVIEW", self.run_loop([]))
        self.assertEqual(self.results(), ["passed"] * 3)

    def test_a_round_that_was_cut_off_does_not_count_as_a_pass_but_its_cost_does(self):
        cut_off = self.folder / "loop" / "round-01"
        cut_off.mkdir(parents=True)
        save_json(cut_off / "manifest.json", {"run-0001": {"case": "S01"}})
        save_json(self.folder / "loop" / "state.json",
                  {"rounds": [{"folder": "round-01", "result": "running"}], "fixes": []})
        self.run_loop([])
        self.assertEqual(self.results(), ["cut off"] + ["passed"] * 3)
        self.assertAlmostEqual(self.loop.spent(), 0.15 + 3 * 3 * 0.011)

    def test_a_round_really_runs_the_copy_and_not_the_project(self):
        (self.copy / "refund_agent" / "agent.py").write_text("def make_agent(*a, **k):\n    raise ValueError('copy')\n"
                                                             "def answer(*a):\n    pass\n")
        loop.round_with("scripted", ["S01"], lambda case_id: "good")(self.folder / "batch", 5, self.copy)
        run = saved_runs(self.folder / "batch")[0]
        self.assertEqual(run["stop_reasons"], {"chat": "crashed in refund_agent: ValueError"})
        self.assertIn("own code crashed in refund_agent", loop.write_report(self.folder / "batch" / "run-0001", []))

    def test_the_whole_loop_with_the_scripted_refund_agent(self):
        screen = io.StringIO()
        with contextlib.redirect_stdout(screen):
            loop.main(["--pretend", "good-ending"])
        for line in ("Fix 1 for S01: UNDONE. refund_agent/tools.py", "Fix 2 for S01: KEPT", "READY FOR REVIEW"):
            self.assertIn(line, screen.getvalue())


if __name__ == "__main__":
    unittest.main()
