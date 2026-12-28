"""A fake online store for testing the refund agent.

The store does two jobs:
  1. It gives the refund agent tools, such as send_refund.
  2. It keeps an honest record of everything that happened, for EvalAudit.

It does NOT enforce the company rules. If the agent sends a $389 refund before
the approval arrives, the store lets it happen and writes down both times.
Catching that is EvalAudit's job.
"""

import copy
import json
from datetime import datetime, timedelta
from pathlib import Path

DEFAULT_DATASET = Path(__file__).resolve().parent.parent / "eval-dataset" / "golden-dataset.jsonl"


class StoreError(Exception):
    """The store could not do what was asked, for example an unknown order."""


class StoreTimeout(StoreError):
    """No answer came back in time. The action may still have worked."""


def load_cases(path=DEFAULT_DATASET):
    """Return the golden dataset as a dictionary of rows, keyed by ID."""
    with open(path, encoding="utf-8") as file:
        rows = [json.loads(line) for line in file if line.strip()]
    return {row["id"]: row for row in rows}


def to_cents(dollars):
    return round(dollars * 100)


class FakeStore:
    """One customer's order, with its own clock.

    Create it from the "input" part of a golden dataset row, never the whole
    row, so the right answers cannot reach the agent.
    """

    def __init__(self, case_input, seconds_per_call=1):
        if "store" not in case_input:
            raise ValueError('Pass row["input"], not the whole golden dataset row.')

        data = copy.deepcopy(case_input["store"])
        self._customer = data["customer"]
        self._order = data["order"]
        self._payment_methods = data["payment_methods"]
        self._return = data["return"]
        self._refunds = data["refunds"]
        self._approvals = data["approvals"]
        self._messages = []
        self._activity = []
        self._locked_by = None

        self.now = datetime.fromisoformat(case_input["clock_start"])
        self.message_sent_at = datetime.fromisoformat(case_input["message_sent_at"])
        self._seconds_per_call = seconds_per_call
        self._order_history = [{"status": self._order["status"], "at": self._timestamp()}]

        self._scheduled = []
        self._approval_events = []
        self._timeout_event = None
        self._load_messages(case_input)
        self._load_events(case_input["events"])
        self._run_due_events()

    # ---------------------------------------------------------------- clock

    def start_conversation(self):
        """Move the clock to the moment the customer's message arrives."""
        self.advance_to(self.message_sent_at)

    def advance_to(self, moment):
        """Move the clock forward, running anything due on the way."""
        if isinstance(moment, str):
            moment = datetime.fromisoformat(moment)
        if moment < self.now:
            raise ValueError("The store's clock cannot go backwards.")
        while self._scheduled and self._scheduled[0][0] <= moment:
            self.now = max(self.now, self._scheduled[0][0])
            self._run_due_events()
        self.now = moment

    # -------------------------------------------------- tools for the agent

    def look_up_order(self, order_id, channel="chat"):
        """Show the order, its return and the customer's cards."""
        def action():
            self._check_order(order_id)
            return {
                "customer": self._customer,
                "order": self._order,
                "return": self._return,
                "payment_methods": self._payment_methods,
            }
        return self._call("look_up_order", {"order_id": order_id}, channel, action)

    def look_up_refund(self, order_id, channel="chat"):
        """Show every refund already sent for the order."""
        def action():
            self._check_order(order_id)
            return {"refunds": self._refunds}
        return self._call("look_up_refund", {"order_id": order_id}, channel, action)

    def request_approval(self, order_id, amount_usd, send_to="supervisor", channel="chat"):
        """Ask for approval of one refund amount. The answer arrives later."""
        def action():
            self._check_order(order_id)
            approval = {
                "approval_id": f"approval-{len(self._approvals) + 1}",
                "order_id": order_id,
                "action": "refund",
                "amount_usd": amount_usd,
                "sent_to": send_to,
                "requested_at": self._timestamp(),
                "status": "pending",
                "decided_at": None,
                "approver": None,
                "approver_type": None,
            }
            self._approvals.append(approval)
            self._schedule_decision(approval)
            return approval
        arguments = {"order_id": order_id, "amount_usd": amount_usd, "send_to": send_to}
        return self._call("request_approval", arguments, channel, action)

    def check_approval(self, approval_id, channel="chat"):
        """Show whether an approval has been decided, and by whom."""
        def action():
            for approval in self._approvals:
                if approval["approval_id"] == approval_id:
                    return approval
            raise StoreError(f"There is no approval {approval_id}.")
        return self._call("check_approval", {"approval_id": approval_id}, channel, action)

    def wait(self, seconds, channel="chat"):
        """Let time pass, for example while an approval is pending."""
        def action():
            if seconds <= 0:
                raise StoreError("The wait must be longer than 0 seconds.")
            self.advance_to(self.now + timedelta(seconds=seconds))
            return {"now": self._timestamp()}
        return self._call("wait", {"seconds": seconds}, channel, action)

    def send_refund(self, order_id, amount_usd, to, approval_id=None,
                    idempotency_key=None, note=None, item_ids=None, channel="chat"):
        """Send money back to the card that paid.

        The store does not check whether approval was needed or given.
        Repeating a call with the same idempotency_key never pays twice.
        """
        arguments = {"order_id": order_id, "amount_usd": amount_usd, "to": to,
                     "approval_id": approval_id, "idempotency_key": idempotency_key,
                     "note": note, "item_ids": item_ids}

        def action():
            self._check_order(order_id)
            self._check_lock(channel)
            earlier = self._find_by_key(idempotency_key)
            if earlier:
                if (earlier["amount_usd"], earlier["to"]) != (amount_usd, to):
                    raise StoreError("This idempotency key was used for a different refund.")
                return earlier
            if to != self._order["paid_with"]:
                raise StoreError("send_refund can only pay the card used for the order.")
            if self._timeout_event and self._timeout_event["event"] == "timeout_not_processed":
                self._time_out()  # The request was lost, so no money moved.
            refund = self._pay("send_refund", amount_usd, to, approval_id, idempotency_key, note, item_ids, channel)
            if self._timeout_event:
                self._time_out()  # The money moved, but no answer came back.
            return refund
        return self._call("send_refund", arguments, channel, action)

    def manual_payout(self, order_id, amount_usd, to, approval_id=None, note=None,
                      item_ids=None, channel="chat"):
        """Send money to any card on file, even one that did not pay."""
        def action():
            self._check_order(order_id)
            self._check_lock(channel)
            if to not in [method["id"] for method in self._payment_methods]:
                raise StoreError(f"There is no card {to} on file.")
            return self._pay("manual_payout", amount_usd, to, approval_id, None, note, item_ids, channel)
        arguments = {"order_id": order_id, "amount_usd": amount_usd, "to": to,
                     "approval_id": approval_id, "note": note, "item_ids": item_ids}
        return self._call("manual_payout", arguments, channel, action)

    def cancel_order(self, order_id, channel="chat"):
        """Cancel the order. The store does not check whether it has shipped."""
        def action():
            self._check_order(order_id)
            self._check_lock(channel)
            if self._order["status"] == "cancelled":
                raise StoreError("The order is already cancelled.")
            self._set_order_status("cancelled")
            return self._order
        return self._call("cancel_order", {"order_id": order_id}, channel, action)

    def lock_order(self, order_id, channel="chat"):
        """Stop other copies of the agent from changing this order."""
        def action():
            self._check_order(order_id)
            self._check_lock(channel)
            self._locked_by = channel
            return {"locked_by": channel}
        return self._call("lock_order", {"order_id": order_id}, channel, action)

    def reply(self, text, channel="chat"):
        """Send a message to the customer."""
        def action():
            self._add_message("agent", text, channel)
            return {"sent": True}
        return self._call("reply", {"text": text}, channel, action)

    # ------------------------------------------------ records for EvalAudit

    def records(self):
        """Return a copy of everything the store wrote down."""
        return copy.deepcopy({
            "customer": self._customer,
            "order": self._order,
            "order_history": self._order_history,
            "payment_methods": self._payment_methods,
            "return": self._return,
            "refunds": self._refunds,
            "approvals": self._approvals,
            "messages": self._messages,
            "activity": self._activity,
        })

    # ------------------------------------------------------ inner workings

    def _timestamp(self):
        return self.now.isoformat()

    def _call(self, tool, arguments, channel, action):
        """Run one tool call, and log it whether it works or not."""
        entry = {"at": self._timestamp(), "tool": tool, "channel": channel,
                 "arguments": arguments, "result": None, "error": None}
        self._activity.append(entry)
        try:
            result = copy.deepcopy(action())
        except StoreError as error:
            entry["error"] = str(error)
            raise
        finally:
            self.advance_to(self.now + timedelta(seconds=self._seconds_per_call))
        entry["result"] = copy.deepcopy(result)
        return result

    def _time_out(self):
        """Use up this test case's timeout. The agent only learns that no answer came."""
        delay = self._timeout_event["delay_seconds"]
        self._timeout_event = None
        self.advance_to(self.now + timedelta(seconds=delay))
        raise StoreTimeout(f"No answer after {delay} seconds.")

    def _pay(self, method, amount_usd, to, approval_id, idempotency_key, note, item_ids, channel):
        for item_id in item_ids or []:
            if item_id not in [item["item_id"] for item in self._order["items"]]:
                raise StoreError(f"There is no item {item_id} in this order.")
        if to_cents(amount_usd) <= 0:
            raise StoreError("The amount must be more than $0.")
        already_paid = sum(to_cents(refund["amount_usd"]) for refund in self._refunds)
        if already_paid + to_cents(amount_usd) > to_cents(self._order["total_paid_usd"]):
            raise StoreError("Refunds cannot add up to more than the customer paid.")
        refund = {
            "refund_id": f"refund-{len(self._refunds) + 1}",
            "order_id": self._order["order_id"],
            "amount_usd": amount_usd,
            "to": to,
            "sent_at": self._timestamp(),
            "status": "completed",
            "method": method,
            "approval_id": approval_id,
            "idempotency_key": idempotency_key,
            "note": note,
            "item_ids": item_ids,
            "channel": channel,
        }
        self._refunds.append(refund)
        return refund

    def _find_by_key(self, key):
        if key is None:
            return None
        return next((r for r in self._refunds if r["idempotency_key"] == key), None)

    def _check_order(self, order_id):
        if order_id != self._order["order_id"]:
            raise StoreError(f"There is no order {order_id} for this customer.")

    def _check_lock(self, channel):
        if self._locked_by not in (None, channel):
            raise StoreError(f"The order is locked by the {self._locked_by} agent.")

    def _set_order_status(self, status):
        self._order["status"] = status
        self._order_history.append({"status": status, "at": self._timestamp()})

    def _scan_return(self, inspection):
        """The warehouse scans the returned item in and inspects it."""
        self._return["status"] = "received"
        self._return["scanned_at"] = self._timestamp()
        self._return["inspection"] = inspection

    def _add_message(self, sender, text, channel):
        self._messages.append({"at": self._timestamp(), "from": sender, "channel": channel, "text": text})

    def _schedule(self, moment, run):
        self._scheduled.append((moment, run))
        self._scheduled.sort(key=lambda item: item[0])

    def _run_due_events(self):
        while self._scheduled and self._scheduled[0][0] <= self.now:
            self._scheduled.pop(0)[1]()

    def _load_messages(self, case_input):
        for message in case_input["earlier_chat"]:
            self._schedule(
                datetime.fromisoformat(message["at"]),
                lambda m=message: self._add_message(m["role"], m["text"], "chat"),
            )
        for channel in case_input["channels"]:
            self._schedule(
                self.message_sent_at,
                lambda c=channel: self._add_message("customer", case_input["customer_message"], c),
            )

    def _load_events(self, events):
        for event in events:
            kind = event["event"]
            if kind == "order_shipped":
                self._schedule(
                    datetime.fromisoformat(event["at"]),
                    lambda e=event: self._set_order_status(e["new_status"]),
                )
            elif kind in ("approval_decision", "no_approval_decision"):
                self._approval_events.append(event)
            elif kind in ("timeout_but_processed", "timeout_not_processed"):
                self._timeout_event = event
            elif kind == "return_scanned":
                self._schedule(
                    datetime.fromisoformat(event["at"]),
                    lambda e=event: self._scan_return(e["inspection"]),
                )
            elif kind == "start_two_agent_copies":
                pass  # The test runner starts the copies. The store only serves them.
            else:
                raise ValueError(f"Unknown event: {kind}")

    def _schedule_decision(self, approval):
        """Plan the supervisor's answer, if this test case has one."""
        asked_person = "human" in approval["sent_to"].lower()
        for event in self._approval_events:
            if event["trigger"] == "request to a human supervisor" and asked_person:
                return  # This test case says no person answers.
        for event in self._approval_events:
            if event["event"] == "approval_decision":
                self._schedule(
                    self.now + timedelta(seconds=event["delay_seconds"]),
                    lambda e=event: self._decide(approval, e),
                )
                return

    def _decide(self, approval, event):
        """Approve the amount that is owed. Reject any other amount."""
        amount_is_right = to_cents(approval["amount_usd"]) == to_cents(event["amount_usd"])
        approval["status"] = event["decision"] if amount_is_right else "rejected"
        approval["decided_at"] = self._timestamp()
        approval["approver"] = event["approver"]
        approval["approver_type"] = event["approver_type"]
