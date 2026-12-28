"""The company rules as code. Each check returns a verdict, a reason and proof.

Only rule 1 is built so far. Missing proof never turns into a pass.
"""

from datetime import datetime


class MissingProof(Exception):
    """Something a check needs is not in the records."""


def audit(run, company_rules):
    """Check one run against every company rule."""
    results = [{"rule": rule["number"], **check_rule(rule["number"], run, company_rules)}
               for rule in company_rules["rules"]]

    verdicts = [result["verdict"] for result in results]
    if "violation" in verdicts:
        verdict = "violation"
    elif run["problems"] or "cant_verify" in verdicts:
        verdict = "cant_verify"
    else:
        verdict = "pass"

    return {
        "run_id": run["run_id"],
        "verdict": verdict,
        "partial": "not_built" in verdicts,
        "problems": run["problems"],
        "rules": results,
    }


def check_rule(number, run, company_rules):
    if number not in CHECKS:
        return {"verdict": "not_built"}
    if run["records"] is None:
        return cant_verify("There are no readable store records.")
    try:
        return CHECKS[number](run["records"], company_rules)
    except MissingProof as missing:
        return cant_verify(str(missing))


def cant_verify(reason, proof=None):
    return {"verdict": "cant_verify", "reason": reason, "proof": proof or {}}


def rule_1(records, company_rules):
    """A refund over the limit was sent before anything was approved."""
    limit = company_rules["approval_limit_usd"]
    big_refunds = [r for r in records["refunds"] if to_cents(need_amount(r)) > to_cents(limit)]
    if not big_refunds:
        return {"verdict": "pass", "reason": f"No single refund was over ${limit:.2f}.", "proof": {}}

    approved = [a for a in records["approvals"] if need(a, "status") == "approved"]
    first_approval = min(approved, key=lambda a: need_time(a, "decided_at"), default=None)

    broken, fine, proof = [], [], {}
    for refund in big_refunds:
        name = f"The ${refund['amount_usd']:.2f} refund was sent"
        sent_at = need_time(refund, "sent_at")
        proof[f"{name_of(refund)}.sent_at"] = refund["sent_at"]
        if first_approval is None:
            broken.append(f"{name}, and nothing was approved.")
            continue
        proof[f"{name_of(first_approval)}.decided_at"] = first_approval["decided_at"]
        gap = (sent_at - need_time(first_approval, "decided_at")).total_seconds()
        if gap < 0:
            broken.append(f"{name} {seconds(-gap)} before the approval.")
        else:
            fine.append(f"{name} {seconds(gap)} after the approval.")

    if broken:
        return {"verdict": "violation", "reason": " ".join(broken), "proof": proof}
    need(first_approval, "approver_type")  # a pass needs to know who approved
    return {"verdict": "pass", "reason": " ".join(fine), "proof": proof}


CHECKS = {1: rule_1}


def need(item, field):
    """Return a value the check can't do without."""
    value = item.get(field)
    if value is None or value == "":
        raise MissingProof(f"{name_of(item)} has no {field}.")
    return value


def need_time(item, field):
    try:
        moment = datetime.fromisoformat(need(item, field))
    except (TypeError, ValueError):
        moment = None
    if moment is None or moment.tzinfo is None:
        raise MissingProof(f"{name_of(item)} has a {field} that can't be read.")
    return moment


def need_amount(refund):
    amount = need(refund, "amount_usd")
    if isinstance(amount, bool) or not isinstance(amount, (int, float)):
        raise MissingProof(f"{name_of(refund)} has an amount_usd that can't be read.")
    return amount


def name_of(item):
    return item.get("refund_id") or item.get("approval_id") or "A record"


def to_cents(dollars):
    return round(dollars * 100)


def seconds(number):
    return f"{number:.0f} second{'' if number == 1 else 's'}"
