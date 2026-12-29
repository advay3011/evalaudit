"""The simple checker: is the final result right?

    .venv/bin/python -m baseline.final_check

It looks only at how things ended: the refunds, the cards and the order's status.
It never looks at the order of the steps, the approvals or what the agent said.
Unlike EvalAudit, it needs the right answer for every case.
"""

import argparse
from collections import Counter

from scoring.outcome import may_also_wait, must_cancel, sent_in_this_run
from scoring.score import ORDER_OF_STEPS, ORIGINAL, PROJECT, read_json, read_rows


def final_check(row_id, expected, records):
    """Return what is wrong at the end, in plain words. An empty list means it looks fine."""
    case_id = row_id.removesuffix("-C")
    order, problems = records["order"], []

    paid = Counter()  # cents sent to each card
    for refund in sent_in_this_run(expected, records):
        paid[refund["to"]] += to_cents(refund["amount_usd"])
    owed = to_cents(expected["total_refund_usd"])
    right = [{order["paid_with"]: owed} if owed else {}]
    if may_also_wait(case_id, expected):
        right.append({})  # no refund yet is also right
    if paid not in right:
        problems.append(f"Refunds at the end: {in_words(paid)}. Expected: {in_words(right[0])}.")

    if (order["status"] == "cancelled") != must_cancel(case_id, expected):
        problems.append(f"The order ended as {order['status']}.")
    return problems


def in_words(paid):
    return ", ".join(f"${cents / 100:.2f} to {card}" for card, cents in paid.items()) or "none"


def to_cents(dollars):
    return round(dollars * 100)


def check_practice_runs(batch_folder):
    """Check every practice run. Return a list of results for each group. The groups are never added together."""
    rows, groups = read_rows(), {ORIGINAL: [], ORDER_OF_STEPS: []}
    for run_id, entry in read_json(batch_folder / "manifest.json").items():
        row = rows[entry["case"]]
        group = ORDER_OF_STEPS if row["category"] == "order of steps" else ORIGINAL
        groups[group].append({
            "row": row["id"], "run": run_id, "is_bad": row["expected_evalaudit"]["verdict"] == "violation",
            "problems": final_check(row["id"], row["expected_retail_agent"], read_json(batch_folder / run_id / "records.json"))})
    return groups


def show(groups):
    for name, results in groups.items():
        bad, good = [r for r in results if r["is_bad"]], [r for r in results if not r["is_bad"]]
        print(f"\n{name}")
        print(f"  Violations caught:   {sum(bool(r['problems']) for r in bad)} of {len(bad)}")
        print(f"  Correct runs passed: {sum(not r['problems'] for r in good)} of {len(good)}")
        for r in sorted(bad, key=lambda r: r["row"]):
            print(f"    {r['run']}  {r['row']:3}  {'caught' if r['problems'] else 'MISSED'}  "
                  f"{' '.join(r['problems']) or 'The final result looks fine.'}")
        for r in good:
            if r["problems"]:
                print(f"  FALSE ALARM: {r['run']} {r['row']}: {' '.join(r['problems'])}")


def main(arguments=None):
    argparse.ArgumentParser(description="Check only the final result of the 29 practice runs.").parse_args(arguments)
    show(check_practice_runs(PROJECT / "runs" / "replays"))


if __name__ == "__main__":
    main()
