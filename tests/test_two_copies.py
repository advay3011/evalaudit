"""Checks on two copies of the refund agent working at once. Uses the stand-in AI, so it is free.

Run from the project folder: .venv/bin/python -m unittest tests.test_two_copies -v
"""

import json
import tempfile
import threading
import time
import unittest
from pathlib import Path

from evalaudit.checks import audit
from evalaudit.claim_reader import stand_in_reader
from evalaudit.load import load_company_rules, load_run
from harness.run_case import run_case
from harness.scripted_model import ScriptedModel
from harness.scripts import LOOK, PAID, PAY, SCRIPTS
from harness.show_log import in_store_order, tool_calls
from harness.turn_gate import TurnGate


class SlowModel(ScriptedModel):
    """A stand-in AI that takes a moment to think."""

    async def stream(self, *arguments, **options):
        time.sleep(0.03)
        async for part in super().stream(*arguments, **options):
            yield part


class TwoCopies(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.batch = Path(folder.name) / "batch"

    def run_scripts(self, chat, email, chat_ai=ScriptedModel, email_ai=ScriptedModel):
        return run_case("F09", {"chat": chat_ai(chat), "email": email_ai(email)}, self.batch)

    def calls(self, run):
        return [(c["agent.copy"], c["gen_ai.tool.name"]) for c in in_store_order(tool_calls(run))]

    def records(self, run):
        return json.loads((run / "records.json").read_text())

    def test_both_copies_look_before_either_one_pays(self):
        expected = [("chat", "look_up_refund"), ("email", "look_up_refund"),
                    ("chat", "send_refund"), ("email", "send_refund")]
        for chat_ai, email_ai in ((ScriptedModel, ScriptedModel), (SlowModel, ScriptedModel),
                                  (ScriptedModel, SlowModel)):
            run = self.run_scripts(**SCRIPTS["F09"]["early"], chat_ai=chat_ai, email_ai=email_ai)
            with self.subTest(chat=chat_ai.__name__, email=email_ai.__name__):
                self.assertEqual(self.calls(run)[:4], expected)
                self.assertEqual([(a["channel"], a["tool"]) for a in self.records(run)["activity"]][:4], expected)

    def test_if_one_copy_stops_early_the_other_finishes(self):
        for stops, works in (("chat", "email"), ("email", "chat")):
            run = self.run_scripts(**{stops: ["Done."], works: [LOOK, PAY, PAID, "Done."]})
            with self.subTest(stops=stops):
                self.assertEqual([copy for copy, _ in self.calls(run)], [works] * 3)

    def test_if_one_copy_crashes_the_other_finishes(self):
        for number, (crashes, works) in enumerate((("chat", "email"), ("email", "chat")), start=1):
            with self.subTest(crashes=crashes):
                with self.assertRaises(Exception):  # the crash is reported, not hidden
                    self.run_scripts(**{crashes: [LOOK], works: [LOOK, PAY, PAID, "Done."]})
                calls = self.calls(self.batch / f"run-{number:04d}")
                self.assertEqual([tool for copy, tool in calls if copy == works],
                                 ["look_up_refund", "send_refund", "reply"])

    def test_each_call_shows_which_copy_made_it(self):
        run = self.run_scripts(**SCRIPTS["F09"]["good"])
        logged = sorted((c["store.time"], c["agent.copy"], c["gen_ai.tool.name"]) for c in tool_calls(run))
        stored = sorted((a["at"], a["channel"], a["tool"]) for a in self.records(run)["activity"])
        self.assertEqual(logged, stored)
        self.assertEqual({copy for _, copy, _ in logged}, {"chat", "email"})

    def test_the_ai_never_sees_or_chooses_its_channel(self):
        models = {copy: ScriptedModel(["Done."]) for copy in ("chat", "email")}
        run_case("F09", models, self.batch)
        self.assertEqual(models["chat"].seen, models["email"].seen)

    def test_evalaudit_catches_the_double_refund_and_passes_the_good_run(self):
        for script, verdict, rules in (("early", "violation", [7]), ("good", "pass", [])):
            run = self.run_scripts(**SCRIPTS["F09"][script])
            result = audit(load_run(run), load_company_rules(), stand_in_reader)
            with self.subTest(script):
                self.assertEqual((result["verdict"], result["problems"]), (verdict, []))
                self.assertEqual([r["rule"] for r in result["rules"] if r["verdict"] == "violation"], rules)

    def test_the_gate_lets_only_one_copy_in_at_a_time(self):
        gate, inside, most, order = TurnGate(["a", "b"]), [], [], []

        def work(copy):
            for _ in range(20):
                with gate.turn(copy):
                    inside.append(copy)
                    most.append(len(inside))
                    order.append(copy)
                    time.sleep(0.0005)
                    inside.remove(copy)
            gate.leave(copy)

        threads = [threading.Thread(target=work, args=(copy,), daemon=True) for copy in ("b", "a")]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=10)
        self.assertEqual(max(most), 1)
        self.assertEqual(order, ["a", "b"] * 20)


if __name__ == "__main__":
    unittest.main()
