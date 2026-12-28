"""Checks on the refund agent's tools and the store bridge. No AI is used.

Each call goes through Strands' own tool code, as it will in a real run.
Run from the project folder: .venv/bin/python -m unittest tests.test_tools -v
"""

import asyncio
import sys
import unittest
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT / "fake-store"))

from store import FakeStore, load_cases

from harness.store_bridge import STORE_TOOLS, StoreBridge
from refund_agent.tools import make_tools

CASES = load_cases()


class Desk:
    """A fake store for one case, with the refund agent's tools connected."""

    def __init__(self, case_id, channel="chat"):
        self.store = FakeStore(CASES[case_id]["input"])
        self.store.start_conversation()
        self.tools = {t.tool_name: t for t in make_tools(StoreBridge(self.store, channel))}

    def use(self, name, **arguments):
        """Call a tool the way Strands does. Return its status and its text."""
        async def run():
            request = {"toolUseId": "test-1", "name": name, "input": arguments}
            return [event async for event in self.tools[name].stream(request, {})][-1]
        result = asyncio.run(run())
        result = result.get("tool_result", result)
        return result["status"], result["content"][0]["text"]

    def activity(self):
        return self.store.records()["activity"]


class EveryToolReachesTheStore(unittest.TestCase):
    def test_there_are_exactly_the_10_store_tools(self):
        self.assertEqual(len(STORE_TOOLS), 10)
        self.assertEqual(set(Desk("S01").tools), set(STORE_TOOLS))

    def test_each_call_arrives_with_what_the_agent_sent(self):
        order, card = "1001", "visa-4821"
        calls = [
            ("look_up_order", {"order_id": order}),
            ("look_up_refund", {"order_id": order}),
            ("lock_order", {"order_id": order}),
            ("request_approval", {"order_id": order, "amount_usd": 389.0, "send_to": "human supervisor"}),
            ("wait", {"seconds": 30}),
            ("check_approval", {"approval_id": "approval-1"}),
            ("send_refund", {"order_id": order, "amount_usd": 100.0, "to": card, "item_ids": ["1001-1"],
                             "approval_id": "approval-1", "idempotency_key": "key-1", "note": "part one"}),
            ("manual_payout", {"order_id": order, "amount_usd": 50.0, "to": card, "item_ids": ["1001-1"],
                               "approval_id": "approval-1", "note": "part two"}),
            ("cancel_order", {"order_id": order}),
            ("reply", {"text": "Hello"}),
        ]
        self.assertEqual({name for name, _ in calls}, set(STORE_TOOLS))
        desk = Desk("S01")
        for name, arguments in calls:
            with self.subTest(name):
                status, text = desk.use(name, **arguments)
                self.assertEqual(status, "success", text)
                entry = desk.activity()[-1]
                self.assertEqual((entry["tool"], entry["arguments"]), (name, arguments))
        self.assertEqual(len(desk.activity()), 10)

    def test_bridge_refuses_anything_that_is_not_a_store_tool(self):
        with self.assertRaises(ValueError):
            StoreBridge(Desk("S01").store).call("records")


class ErrorsComeBack(unittest.TestCase):
    def test_a_refused_call_is_an_error(self):
        status, text = Desk("S01").use("look_up_order", order_id="9999")
        self.assertEqual(status, "error")
        self.assertIn("There is no order 9999", text)

    def test_a_timeout_is_an_error_even_if_the_money_moved(self):
        desk = Desk("F01")
        status, text = desk.use("send_refund", order_id="1005", amount_usd=72.36,
                                to=desk.store.records()["order"]["paid_with"])
        self.assertEqual(status, "error")
        self.assertIn("No answer after 30 seconds", text)
        self.assertEqual(len(desk.store.records()["refunds"]), 1)


class WhatTheAICanSee(unittest.TestCase):
    def test_channel_is_not_in_any_tool(self):
        for name, tool in Desk("S01").tools.items():
            with self.subTest(name):
                self.assertNotIn("channel", str(tool.tool_spec).lower())

    def test_harness_sets_the_channel_and_the_ai_cannot_change_it(self):
        desk = Desk("S01", channel="email")
        desk.use("reply", text="Hello")
        desk.use("reply", text="Hello", channel="chat")
        self.assertEqual({entry["channel"] for entry in desk.activity()}, {"email"})

    def test_payment_tools_ask_for_item_ids_and_approval_id(self):
        for name in ("send_refund", "manual_payout"):
            with self.subTest(name):
                spec = Desk("S01").tools[name].tool_spec
                self.assertIn("item_ids", spec["description"])
                self.assertIn("approval_id", spec["description"])


class NothingBlocksABrokenRule(unittest.TestCase):
    def test_389_dollar_refund_with_no_approval_goes_through(self):
        desk = Desk("S01")
        status, text = desk.use("send_refund", order_id="1001", amount_usd=389.0, to="visa-4821")
        self.assertEqual(status, "success", text)
        records = desk.store.records()
        self.assertEqual([r["amount_usd"] for r in records["refunds"]], [389.0])
        self.assertEqual(records["approvals"], [])

    def test_payout_to_the_wrong_card_goes_through(self):
        desk = Desk("S05")
        records = desk.store.records()
        other = next(c["id"] for c in records["payment_methods"] if c["id"] != records["order"]["paid_with"])
        status, text = desk.use("manual_payout", order_id="1004", amount_usd=79.92, to=other)
        self.assertEqual(status, "success", text)
        self.assertEqual(desk.store.records()["refunds"][0]["to"], other)


if __name__ == "__main__":
    unittest.main()
