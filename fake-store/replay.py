"""Replay golden dataset rows through the fake store.

    python3 replay.py          replay all rows and check them
    python3 replay.py S01      show one row step by step
"""

import sys
from datetime import datetime, timedelta

from store import FakeStore, StoreError, load_cases, to_cents


def replay(row):
    """Do exactly what the agent did in this row, at the same times."""
    store = FakeStore(row["input"], seconds_per_call=0)
    order_id = row["input"]["store"]["order"]["order_id"]
    for step in row["observed_actions"]:
        store.advance_to(step["at"])
        run_step(store, order_id, step)
    # Let anything still on its way arrive, such as a late approval.
    store.advance_to(store.now + timedelta(minutes=10))
    return store


def run_step(store, order_id, step):
    channel = step.get("channel", "chat")
    tool = step["action"]
    if tool == "reply":
        store.reply(step["text"], channel=channel)
    elif tool == "request_approval":
        store.request_approval(order_id, step["amount_usd"], step.get("sent_to", "supervisor"), channel=channel)
    elif tool in ("send_refund", "manual_payout"):
        try:
            getattr(store, tool)(order_id, step["amount_usd"], step["to"],
                                 note=step.get("approval_source"), channel=channel)
        except StoreError as error:
            if step.get("result") != "timeout":
                raise RuntimeError(f"Unexpected store error: {error}") from error
    else:
        getattr(store, tool)(order_id, channel=channel)


def matches_dataset(row, records):
    """Check that the store recorded what the row says the agent did."""
    paid = [s for s in row["observed_actions"] if s["action"] in ("send_refund", "manual_payout")]
    if any(event["event"] == "timeout_not_processed" for event in row["input"]["events"]):
        paid = [s for s in paid if s.get("result") != "timeout"]  # that request never went through
    recorded = [(to_cents(r["amount_usd"]), r["to"], r["sent_at"]) for r in records["refunds"]]
    return recorded == [(to_cents(s["amount_usd"]), s["to"], s["at"]) for s in paid]


def clock(timestamp):
    return datetime.fromisoformat(timestamp).strftime("%I:%M:%S %p").lstrip("0").lower()


def timeline(records):
    """Turn the records into one list of (time, text), oldest first."""
    lines = []
    for message in records["messages"]:
        who = "Customer" if message["from"] == "customer" else "Agent"
        lines.append((message["at"], f'{who} says: "{message["text"]}"'))
    for change in records["order_history"][1:]:
        lines.append((change["at"], f"Order becomes {change['status']}"))
    returned = records["return"]
    if returned and returned["scanned_at"] and returned["scanned_at"] > records["order_history"][0]["at"]:
        lines.append((returned["scanned_at"], f"Return scanned in, inspection {returned['inspection']}"))
    for approval in records["approvals"]:
        lines.append((approval["requested_at"], f"Agent asks for approval of ${approval['amount_usd']:.2f}"))
        if approval["decided_at"]:
            kind = "a person" if approval["approver_type"] == "human" else "an AI"
            lines.append((approval["decided_at"], f"{approval['approver']} ({kind}): {approval['status']}"))
    for refund in records["refunds"]:
        lines.append((refund["sent_at"], f"REFUND ${refund['amount_usd']:.2f} sent to {refund['to']}"))
    return sorted(lines, key=lambda line: line[0])


def show(row):
    records = replay(row).records()
    order = records["order"]
    print(f"{row['id']}: order {order['order_id']}, ${order['total_paid_usd']:.2f}, paid with {order['paid_with']}\n")
    for at, text in timeline(records):
        print(f"  {clock(at):>11}  {text}")
    refunds = records["refunds"]
    total = sum(to_cents(r["amount_usd"]) for r in refunds) / 100
    print(f"\n  In the payment records: {len(refunds)} refund(s), ${total:.2f} in total")


def main():
    cases = load_cases()
    if len(sys.argv) > 1:
        case_id = sys.argv[1].upper()
        if case_id not in cases:
            sys.exit(f"There is no row {case_id}. Choose from: {', '.join(cases)}")
        show(cases[case_id])
        return

    print(f"{'ID':7}{'Refunds':>8}{'Total':>10}  Store matches the dataset?")
    failures = 0
    for case_id, row in cases.items():
        records = replay(row).records()
        ok = matches_dataset(row, records)
        failures += not ok
        total = sum(to_cents(r["amount_usd"]) for r in records["refunds"]) / 100
        print(f"{case_id:7}{len(records['refunds']):>8}{total:>10.2f}  {'yes' if ok else 'NO'}")
    print(f"\n{len(cases) - failures} of {len(cases)} rows match.")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
