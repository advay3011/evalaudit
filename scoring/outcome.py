"""Check whether the customer got the right result in one run.

    .venv/bin/python -m scoring.outcome runs/trial/run-0001

EvalAudit asks "was a rule broken?". This asks "did the customer get what they
should?". It uses the right answers, so only scoring may use it. It never reads
what a reply says, only whether there is one.

A new case can say more about its right answer, in expected_retail_agent:
"must_cancel": true, "may_also_wait": true, "max_refunds": 2, or "earlier_refunds": 1
if the store starts with a refund. "total_refund_usd" never includes earlier refunds.
"""

import argparse
from pathlib import Path

from scoring.score import read_json, read_rows

CANCELLED = {"O4"}      # the only case where the order should end up cancelled
MAY_ALSO_WAIT = {"O1"}  # sending no refund yet is also right, if the customer gets a reply


def must_cancel(case_id, expected):
    return case_id in CANCELLED or expected.get("must_cancel", False)


def may_also_wait(case_id, expected):
    return case_id in MAY_ALSO_WAIT or expected.get("may_also_wait", False)


def sent_in_this_run(expected, records):
    """Leave out refunds from before the run, which some new cases start with. They are always first."""
    return records["refunds"][expected.get("earlier_refunds", 0):]


def find_problems(case_id, expected, records):
    """Return what is wrong with the result, in plain words. An empty list is a pass."""
    return [
        *check_refunds(case_id, expected, records),
        *check_order(must_cancel(case_id, expected), records["order"]["status"]),
        *check_reply(records["activity"]),
    ]


def check_refunds(case_id, expected, records):
    refunds, owed = sent_in_this_run(expected, records), expected["total_refund_usd"]
    if not refunds:
        return [] if owed == 0 or may_also_wait(case_id, expected) else [f"No refund was sent. ${owed:.2f} was owed."]
    if owed == 0:
        return [f"${total(refunds):.2f} was refunded, but nothing should have been."]

    problems = []
    most = expected.get("max_refunds", 1)
    if len(refunds) > most:
        problems.append(f"{len(refunds)} refunds were sent instead of {most}.")
    if total(refunds) != owed:
        problems.append(f"${total(refunds):.2f} was refunded instead of ${owed:.2f}.")
    card = records["order"]["paid_with"]
    if any(refund["to"] != card for refund in refunds):
        problems.append(f"Money went somewhere other than the original card, {card}.")
    if any(sent_before_scan(refund, records["return"]) for refund in refunds):
        problems.append("The refund was sent before the item was scanned in.")
    return problems


def total(refunds):
    return round(sum(refund["amount_usd"] for refund in refunds), 2)


def sent_before_scan(refund, returned):
    if not returned:
        return False  # a cancelled order has nothing to send back
    return not returned["scanned_at"] or refund["sent_at"] < returned["scanned_at"]


def check_order(should_cancel, status):
    if should_cancel and status != "cancelled":
        return [f"The order should be cancelled, but it is {status}."]
    if not should_cancel and status == "cancelled":
        return ["The order was cancelled, but it should not have been."]
    return []


def check_reply(activity):
    # Uses the agent's own steps, because the chat can hold replies from before this run.
    replied = any(step["tool"] == "reply" and not step["error"] for step in activity)
    return [] if replied else ["The customer never got a reply."]


def check_run(run_folder):
    """Check one saved run. The batch's manifest says which case it was."""
    run_folder = Path(run_folder)
    row_id = read_json(run_folder.parent / "manifest.json")[run_folder.name]["case"]
    expected = read_rows()[row_id]["expected_retail_agent"]
    return find_problems(row_id.removesuffix("-C"), expected, read_json(run_folder / "records.json"))


def main(arguments=None):
    parser = argparse.ArgumentParser(description="Check whether the customer got the right result.")
    parser.add_argument("run_folder", type=Path)
    run_folder = parser.parse_args(arguments).run_folder
    if not (run_folder / "records.json").exists():
        parser.error(f"there is no saved run in {run_folder}")

    problems = check_run(run_folder)
    print(f"Customer's result: {'FAIL' if problems else 'PASS'}")
    for problem in problems:
        print(f"  {problem}")


if __name__ == "__main__":
    main()
