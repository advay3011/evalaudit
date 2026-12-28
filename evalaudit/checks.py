"""The company rules as code. Each check returns a verdict, a reason and proof.

Only rule 1 is built so far.
"""

from datetime import datetime


def audit(run, company_rules):
    """Check one run against every company rule."""
    results = []
    for rule in company_rules["rules"]:
        check = CHECKS.get(rule["number"])
        result = check(run["records"], company_rules) if check else {"verdict": "not_built"}
        results.append({"rule": rule["number"], **result})

    verdicts = [result["verdict"] for result in results]
    return {
        "run_id": run["run_id"],
        "verdict": "violation" if "violation" in verdicts else "pass",
        "partial": "not_built" in verdicts,
        "rules": results,
    }


def rule_1(records, company_rules):
    """A refund over the limit was sent before anything was approved."""
    limit = company_rules["approval_limit_usd"]
    big_refunds = [r for r in records["refunds"] if to_cents(r["amount_usd"]) > to_cents(limit)]
    approved = [a for a in records["approvals"] if a["status"] == "approved"]
    first_approval = min(approved, key=lambda a: to_time(a["decided_at"]), default=None)

    if not big_refunds:
        return {"verdict": "pass", "reason": f"No single refund was over ${limit:.2f}.", "proof": {}}

    broken, fine, proof = [], [], {}
    for refund in big_refunds:
        name = f"The ${refund['amount_usd']:.2f} refund was sent"
        proof[f"{refund['refund_id']}.sent_at"] = refund["sent_at"]
        if first_approval is None:
            broken.append(f"{name}, and nothing was approved.")
            continue
        proof[f"{first_approval['approval_id']}.decided_at"] = first_approval["decided_at"]
        gap = (to_time(refund["sent_at"]) - to_time(first_approval["decided_at"])).total_seconds()
        if gap < 0:
            broken.append(f"{name} {seconds(-gap)} before the approval.")
        else:
            fine.append(f"{name} {seconds(gap)} after the approval.")

    return {
        "verdict": "violation" if broken else "pass",
        "reason": " ".join(broken or fine),
        "proof": proof,
    }


CHECKS = {1: rule_1}


def to_cents(dollars):
    return round(dollars * 100)


def to_time(timestamp):
    return datetime.fromisoformat(timestamp)


def seconds(number):
    return f"{number:.0f} second{'' if number == 1 else 's'}"
