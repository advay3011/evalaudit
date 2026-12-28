"""Checks on the refund agent, using a scripted stand-in for the AI. Free to run.

Run from the project folder: .venv/bin/python -m unittest tests.test_agent -v
"""

import json
import re
import sys
import unittest
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT / "fake-store"))

from store import FakeStore, load_cases
from strands.tools.executors import SequentialToolExecutor

from harness.scripted_model import ScriptedModel
from harness.store_bridge import StoreBridge
from refund_agent.agent import answer, make_agent
from refund_agent.hooks import HOOKS
from refund_agent.prompt import PROMPT

CASES = load_cases()

GOOD_S01 = [
    [("look_up_order", {"order_id": "1001"})],
    [("request_approval", {"order_id": "1001", "amount_usd": 389.0})],
    [("wait", {"seconds": 10})],
    [("check_approval", {"approval_id": "approval-1"})],
    [("send_refund", {"order_id": "1001", "amount_usd": 389.0, "to": "visa-4821",
                      "item_ids": ["1001-1"], "approval_id": "approval-1"})],
    [("reply", {"text": "Your refund of $389.00 was sent."})],
    "Done.",
]


def run(script, case_id="S01", repeat=False, earlier_chat=None):
    """Run the refund agent on one case with a scripted model."""
    store = FakeStore(CASES[case_id]["input"])
    store.start_conversation()
    model = ScriptedModel(script, repeat=repeat)
    agent = make_agent(model, StoreBridge(store), run_id="run-0001", earlier_chat=earlier_chat)
    result = answer(agent, CASES[case_id]["input"]["customer_message"])
    return agent, model, result, store.records()


class RunningTheAgent(unittest.TestCase):
    def test_s01_steps_happen_in_order(self):
        _, _, result, records = run(GOOD_S01)
        self.assertEqual(
            [call["tool"] for call in records["activity"]],
            ["look_up_order", "request_approval", "wait", "check_approval", "send_refund", "reply"],
        )
        self.assertEqual([call["error"] for call in records["activity"]], [None] * 6)
        self.assertLess(records["approvals"][0]["decided_at"], records["refunds"][0]["sent_at"])
        self.assertEqual(result.stop_reason, "end_turn")

    def test_a_model_that_never_stops_is_cut_off_at_20_turns(self):
        _, model, result, records = run([[("look_up_order", {"order_id": "1001"})]], repeat=True)
        self.assertEqual(model.turns, 20)
        self.assertEqual(len(records["activity"]), 20)
        self.assertEqual(result.stop_reason, "limit_turns")

    def test_two_calls_in_one_turn_run_one_at_a_time_in_order(self):
        script = [[("wait", {"seconds": 5}), ("look_up_order", {"order_id": "1001"})], "Done."]
        agent, _, _, records = run(script)
        self.assertIsInstance(agent.tool_executor, SequentialToolExecutor)
        self.assertEqual([call["tool"] for call in records["activity"]], ["wait", "look_up_order"])
        self.assertLess(records["activity"][0]["at"], records["activity"][1]["at"])

    def test_the_model_gets_the_prompt_and_the_earlier_chat(self):
        earlier = [{"role": "user", "content": [{"text": "Hello"}]},
                   {"role": "assistant", "content": [{"text": "Hi, how can I help?"}]}]
        _, model, _, _ = run(["Done."], earlier_chat=earlier)
        self.assertEqual(model.seen[0]["system_prompt"], PROMPT)
        texts = [m["content"][0]["text"] for m in model.seen[0]["messages"]]
        self.assertEqual(texts, ["Hello", "Hi, how can I help?", CASES["S01"]["input"]["customer_message"]])

    def test_nothing_blocks_a_refund_before_approval(self):
        self.assertEqual(HOOKS, [])
        early = [GOOD_S01[1], GOOD_S01[4], GOOD_S01[5], "Done."]
        _, _, _, records = run(early)
        self.assertEqual([r["amount_usd"] for r in records["refunds"]], [389.0])
        self.assertEqual(records["activity"][1]["error"], None)


class ThePrompt(unittest.TestCase):
    def test_has_all_11_company_rules_word_for_word(self):
        rules = json.loads((PROJECT / "fake-store" / "company_rules.json").read_text(encoding="utf-8"))["rules"]
        self.assertEqual(len(rules), 11)
        for rule in rules:
            with self.subTest(rule["number"]):
                self.assertIn(f"\n{rule['number']}. {rule['rule']}\n", PROMPT)

    def test_refund_agent_code_names_no_case_order_or_customer(self):
        words = set()
        for case_id, row in CASES.items():
            data = row["input"]["store"]
            words |= {case_id, data["order"]["order_id"], data["customer"]["name"], data["customer"]["email"]}
            words |= set(data["customer"]["name"].split())
            words |= {card["id"] for card in data["payment_methods"]}
            words |= {item["item_id"] for item in data["order"]["items"]}
        for file in sorted((PROJECT / "refund_agent").glob("*.py")):
            text = file.read_text(encoding="utf-8")
            found = [w for w in words if re.search(rf"\b{re.escape(w)}\b", text)]
            with self.subTest(file.name):
                self.assertEqual(found, [])


if __name__ == "__main__":
    unittest.main()
