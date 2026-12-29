"""Passes the refund agent's tool calls to the fake store.

The harness makes one bridge for each copy of the refund agent. The bridge
adds the channel ("chat" or "email"), so the AI never sees or chooses it.

It does not check the company rules. If the refund agent breaks one, the call
goes through and the store records it. Catching that is EvalAudit's job.
"""

from opentelemetry import trace

from harness.turn_gate import TurnGate

STORE_TOOLS = (
    "look_up_order",
    "look_up_refund",
    "request_approval",
    "check_approval",
    "wait",
    "send_refund",
    "manual_payout",
    "cancel_order",
    "lock_order",
    "reply",
)


class StoreBridge:
    def __init__(self, store, channel="chat", gate=None):
        self._store = store
        self._channel = channel
        self._gate = gate or TurnGate([channel])  # with one copy, it is always its turn

    def call(self, tool_name, **arguments):
        """Run one store tool and return its result.

        StoreError (refused) and StoreTimeout (no answer) are passed on, and
        Strands turns them into an error result that the AI can read.
        """
        if tool_name not in STORE_TOOLS:
            raise ValueError(f"{tool_name} is not one of the store's tools.")
        with self._gate.turn(self._channel):
            trace.get_current_span().set_attribute("store.time", self._store.now.isoformat())
            return getattr(self._store, tool_name)(**arguments, channel=self._channel)
