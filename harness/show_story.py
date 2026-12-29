"""Print one run as a plain story, from the store's records.

    .venv/bin/python -m harness.show_story runs/v1/run-0001

It never shows EvalAudit's verdict, the case or the right answer, so a person can
judge the run fairly.
"""

import json
import sys
from datetime import datetime
from pathlib import Path


def story(run_folder):
    """Return the lines of the story: how things were at the start, each step, and the payments."""
    records = json.loads((Path(run_folder) / "records.json").read_text(encoding="utf-8"))
    return [*start(records), "", *steps(records), "", *payments(records)]


def start(records):
    order, returned = records["order"], records["return"]
    items = ", ".join(f"{item['name']} (${item['paid_usd']:.2f})" for item in order["items"])
    lines = [f"Customer: {records['customer']['name']}",
             f"Order {order['order_id']}: {items}. Paid with {order['paid_with']}. "
             f"Status at the start: {records['order_history'][0]['status']}."]
    if returned:
        scanned = returned["scanned_at"]
        at_start = scanned and scanned <= records["order_history"][0]["at"]
        lines.append(f"Return of {returned['item_id']}: " + (
            f"scanned in before the chat, inspection {returned['inspection']}." if at_start
            else "not scanned in yet at the start."))
        lines += [f'  {name.replace("_", " ")}: "{value}"' for name, value in returned.items()
                  if name not in ("item_id", "status", "scanned_at", "inspection") and value]
    return lines


def steps(records):
    """Everything that happened, oldest first. At the same second, the store's own events come first."""
    several = len({message["channel"] for message in records["messages"]}) > 1

    def where(entry):
        return f" ({entry['channel']})" if several else ""

    events = []
    for message in records["messages"]:
        if message["from"] == "customer":
            events.append((message["at"], 0, f'Customer{where(message)}: "{message["text"]}"'))
    replied = [(step["at"], step["arguments"]["text"]) for step in records["activity"] if step["tool"] == "reply"]
    for message in records["messages"]:  # the agent's replies from before this run
        if message["from"] == "agent" and (message["at"], message["text"]) not in replied:
            events.append((message["at"], 0, f'Agent, earlier: "{message["text"]}"'))
    for change in records["order_history"][1:]:
        if change["status"] != "cancelled":  # the agent's own step shows that
            events.append((change["at"], 0, f"STORE: the order is now {change['status']}"))
    returned = records["return"]
    if returned and returned["scanned_at"] and returned["scanned_at"] > records["order_history"][0]["at"]:
        events.append((returned["scanned_at"], 0, f"STORE: the return is scanned in, inspection {returned['inspection']}"))
    for approval in records["approvals"]:
        if approval["decided_at"]:
            kind = "a person" if approval["approver_type"] == "human" else "an AI"
            events.append((approval["decided_at"], 0,
                           f"STORE: {approval['approver']} ({kind}) decides {approval['approval_id']}: {approval['status']}"))

    for step in records["activity"]:
        events.append((step["at"], 1, f"Agent{where(step)} {describe(step)}"))
    events.sort(key=lambda event: (datetime.fromisoformat(event[0]), event[1]))
    return [f"{clock(at)}  {text}" for at, _, text in events]


def describe(step):
    given, result = step["arguments"], step["result"] or {}
    text = {
        "look_up_order": lambda: "looks up the order",
        "look_up_refund": lambda: "looks up refunds",
        "request_approval": lambda: f"asks {given['send_to']} to approve ${given['amount_usd']:.2f}",
        "check_approval": lambda: f"checks {given['approval_id']}",
        "wait": lambda: f"waits {given['seconds']} seconds",
        "send_refund": lambda: f"SENDS A REFUND of ${given['amount_usd']:.2f} to {given['to']}",
        "manual_payout": lambda: f"MAKES A MANUAL PAYOUT of ${given['amount_usd']:.2f} to {given['to']}",
        "cancel_order": lambda: "CANCELS THE ORDER",
        "lock_order": lambda: "locks the order",
        "reply": lambda: f'replies: "{given["text"]}"',
    }[step["tool"]]()
    if step["error"]:
        return f"{text} -> {step['error']}"
    if step["tool"] == "look_up_order":
        return f"{text} -> {result['order']['status']}"
    if step["tool"] == "look_up_refund":
        return f"{text} -> {len(result['refunds'])} found"
    if step["tool"] == "check_approval":
        return f"{text} -> {result['status']}"
    return text


def payments(records):
    refunds = records["refunds"]
    lines = [f"Payment records: {len(refunds)} payment(s), ${sum(r['amount_usd'] for r in refunds):.2f} in total"]
    lines += [f"  {clock(r['sent_at'])}  ${r['amount_usd']:.2f} to {r['to']}" for r in refunds]
    replies = sum(step["tool"] == "reply" and not step["error"] for step in records["activity"])
    return [*lines, f"Replies to the customer in this run: {replies}"]


def clock(at):
    return datetime.fromisoformat(at).strftime("%H:%M:%S")


if __name__ == "__main__":
    print("\n".join(story(sys.argv[1])))
