"""Write the failure report: what the coding agent gets to read about one failed run.

    .venv/bin/python -m loop.report runs/v1/run-0007

It says what went wrong and what happened. It never holds a case ID, a right
answer or an amount that was expected, and it never suggests a fix.
"""

import argparse
import json
import re
from pathlib import Path

from baseline.ai_judge import what_happened
from evalaudit.load import load_company_rules
from scoring.outcome import check_run

# The outcome check's messages hold right answers, such as the amount owed. The report only says which kind it was.
KINDS = [
    (r"No refund was sent\.", "No refund was sent."),
    (r"\$\S+ was refunded, but nothing should have been\.", "Too much was refunded."),
    (r"\d+ refunds were sent instead of 1\.", "Too many refunds were sent."),
    (r"Money went somewhere other than the original card", "The money went to the wrong card."),
    (r"The refund was sent before the item was scanned in\.", "The refund was sent too early."),
    (r"The order should be cancelled", "The order was not cancelled."),
    (r"The order was cancelled", "The order was cancelled."),
    (r"The customer never got a reply\.", "The customer got no reply."),
]


def kind_of(problem):
    if amounts := re.match(r"\$([\d.]+) was refunded instead of \$([\d.]+)\.$", problem):
        sent, owed = map(float, amounts.groups())
        return "Too much was refunded." if sent > owed else "Too little was refunded."
    for pattern, kind in KINDS:
        if re.match(pattern, problem):
            return kind
    raise ValueError("The outcome check said something the report doesn't know, so it can't be passed on safely.")


def write_report(run_folder, outcome_problems, seen_by_person=None):
    """Return the report as text. outcome_problems is what the outcome check found.

    seen_by_person is a problem that a person found by reading the run, when the checks found none.
    """
    run_folder = Path(run_folder)
    found = json.loads((run_folder / "verdict.json").read_text(encoding="utf-8"))
    run_file = run_folder / "run.json"  # a practice run has none
    reasons = json.loads(run_file.read_text(encoding="utf-8"))["stop_reasons"] if run_file.exists() else {}
    crashes = sorted({reason for reason in reasons.values() if reason.startswith("crashed in refund_agent")})
    if (found["partial"] or found["verdict"] == "cant_verify") and not crashes:
        raise ValueError("EvalAudit couldn't check this run, so there is nothing to fix yet. A person must look.")
    broken = [rule for rule in found["rules"] if rule["verdict"] == "violation"]
    kinds = list(dict.fromkeys(map(kind_of, outcome_problems)))  # each kind once
    if not broken and not kinds and not crashes and not seen_by_person:
        raise ValueError("This run passed, so there is no failure to report.")

    lines = ["# Failure report", "", "## What went wrong", ""]
    lines += [f"- The refund agent's own code {reason}." for reason in crashes]
    for rule in broken:
        lines += [f"- Broke rule {rule['rule']}. {rule['reason']}", f"  Proof: {json.dumps(rule['proof'])}"]
    lines += [f"- Wrong result for the customer: {kind}" for kind in kinds]
    lines += [f"- Found by a person who read this run: {seen_by_person}"] if seen_by_person else []
    lines += ["", "## The company rules", ""]
    lines += [f"{rule['number']}. {rule['rule']}" for rule in load_company_rules()["rules"]]
    lines += ["", "## What happened, step by step", ""]
    lines.append(what_happened(json.loads((run_folder / "records.json").read_text(encoding="utf-8"))))
    if unsent := last_words(run_folder / "log.jsonl"):
        lines += ["", "## What the agent wrote at the end, outside its tools", "",
                  "The customer can't see this text.", ""]
        lines += [json.dumps({"channel": channel, "text": text}) for channel, text in unsent]
    return "\n".join(lines) + "\n"


def last_words(log_file):
    """Return [(channel, text)]: what each copy of the agent wrote when it stopped. A practice run has no log."""
    if not log_file.exists():
        return []
    found = []
    for step in map(json.loads, log_file.read_text(encoding="utf-8").splitlines()):
        if step["attributes"]["gen_ai.operation.name"] != "invoke_agent":
            continue
        for event in step["events"]:
            for message in json.loads(event["attributes"].get("gen_ai.output.messages", "[]")):
                text = " ".join(part["content"] for part in message["parts"] if part["type"] == "text").strip()
                if text:
                    found.append((step["attributes"]["agent.copy"], text))
    return found


def main(arguments=None):
    parser = argparse.ArgumentParser(description="Print the failure report for one run.")
    parser.add_argument("run_folder", type=Path)
    run_folder = parser.parse_args(arguments).run_folder
    if not (run_folder / "verdict.json").exists():
        parser.error(f"there is no checked run in {run_folder}")
    try:
        print(write_report(run_folder, check_run(run_folder)), end="")
    except ValueError as problem:
        parser.error(str(problem))


if __name__ == "__main__":
    main()
