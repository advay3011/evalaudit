"""One more fix, for a problem that a person found and the checks missed: a wrong message to the customer.

    .venv/bin/python -m loop.person_fix --pretend            stand-in AIs, free
    .venv/bin/python -m loop.person_fix --show-report        print the failure report, free
    .venv/bin/python -m loop.person_fix --real --rounds 1    costs money, at most $2 for everything

It starts from the final code of loop-1, in a new copy. The coding agent writes one
fix, never more. Then all 15 cases run. It stops at the first failure. No check can
see this problem, so it prints the customer's messages for a person to read.
Running it again with --rounds 3 carries on, up to 3 rounds in all.
"""

import argparse
import os
import shutil
import tempfile
import time
from pathlib import Path

from harness.run_batch import read_json, read_manifest
from harness.run_case import PROJECT
from loop.coding_agent import AGENT_FOLDER, claude_code, git, stand_in
from loop.loop import FIX_USD, MAX_MINUTES, ROUND_USD, Loop, round_with, signed_in
from loop.report import write_report

LOOP_1_CODE = PROJECT.parent / "evalaudit-loop" / "loop-1"
SEEN_IN = PROJECT / "runs" / "loop-1" / "round-10"
CASE = "F09"
PROBLEM = ("one copy of the refund agent told the customer that the refund was still to be sent, "
           "after the other copy had already sent it.")
LIMIT_USD = 2.00


class PersonFix(Loop):
    def keep(self, new_code, number):
        shutil.rmtree(self.copy / AGENT_FOLDER)
        shutil.copytree(new_code, self.copy / AGENT_FOLDER)
        git(self.copy, "add", "--all")
        git(self.copy, "commit", "--quiet", "-m", "Fix 8, asked for by a person")

    def run(self, rounds):
        self.stop_at = time.monotonic() + MAX_MINUTES * 60
        if not self.state["fixes"]:
            if problem := self.cant_start(FIX_USD, "fix") or self.next_fix(CASE, report()):
                return self.stop(problem)
        if self.state["fixes"][0]["result"] != "kept":
            return self.stop("ASK ADVAY: the fix was not kept.")
        while len(self.state["rounds"]) < rounds:
            if any(entry["result"] != "passed" for entry in self.state["rounds"]):
                return self.stop("ASK ADVAY: an earlier round did not pass.")
            if problem := self.cant_start(ROUND_USD, "round"):
                return self.stop(problem)
            failed, problem = self.next_round()
            show_messages(self.folder / self.state["rounds"][-1]["folder"])
            if problem or failed:
                return self.stop(problem or "ASK ADVAY: a case failed.")
        return self.stop(f"READ THE MESSAGES: {self.passes_in_a_row()} of 3 rounds passed.")


def run_of_the_case(batch, case_id=CASE):
    return next((batch / run_id for run_id, entry in read_manifest(batch).items() if entry["case"] == case_id), None)


def report():
    return write_report(run_of_the_case(SEEN_IN), [], seen_by_person=PROBLEM)


def show_messages(batch, case_id=CASE):
    """Print what each copy of the refund agent told the customer, next to when the money was sent."""
    folder = run_of_the_case(batch, case_id)
    if not folder or not (folder / "records.json").exists():
        return print("  No messages to read.")
    records = read_json(folder / "records.json")
    events = [(refund["sent_at"], f"(${refund['amount_usd']:.2f} was sent)") for refund in records["refunds"]]
    events += [(message["at"], f"{message['channel']}: {message['text']}")
               for message in records["messages"] if message["from"] == "agent"]
    print(f"  For a person to read, {case_id}:")
    for at, text in sorted(events):
        print(f"    {at[11:19]} {text}")


def main(arguments=None):
    parser = argparse.ArgumentParser(description="Let the coding agent write one fix that a person asked for.")
    kind = parser.add_mutually_exclusive_group(required=True)
    kind.add_argument("--pretend", action="store_true", help="stand-in AIs, free")
    kind.add_argument("--show-report", action="store_true", help="print the failure report, free")
    kind.add_argument("--real", action="store_true", help="use the real AIs. This costs money")
    parser.add_argument("--rounds", type=int, choices=[1, 2, 3], default=1, help="how many rounds in all")
    options = parser.parse_args(arguments)
    if options.show_report:
        return print(report(), end="")
    if options.pretend:
        print("PRETEND: stand-in AIs, pretend money. Nothing is spent.\n")
        with tempfile.TemporaryDirectory() as folder:
            copy = Path(folder) / "agent"
            shutil.copytree(LOOP_1_CODE, copy)
            run_round = round_with("scripted", script_for=lambda case_id: "good")
            return PersonFix(Path(folder) / "loop", copy, LIMIT_USD, run_round, stand_in).run(options.rounds)

    if missing := [n for n in ("CODING_MODEL_ID", "MODEL_ID", "AWS_PROFILE", "AWS_REGION") if not os.environ.get(n)]:
        parser.error(f"these settings are missing: {', '.join(missing)}")
    if not shutil.which(os.environ.get("CLAUDE_BIN") or "claude"):
        parser.error("Claude Code was not found. Set CLAUDE_BIN to where it is")
    copy = PROJECT.parent / "evalaudit-loop" / "loop-1-person"
    if not copy.exists():
        shutil.copytree(LOOP_1_CODE, copy)
    return PersonFix(PROJECT / "runs" / "loop-1-person", copy, LIMIT_USD, round_with(os.environ["MODEL_ID"]),
                     claude_code, signed_in=signed_in).run(options.rounds)


if __name__ == "__main__":
    main()
