"""The loop's last try: carry on from the code with 8 fixes, with at most 2 more.

    .venv/bin/python -m loop.last_try --pretend    stand-in AIs, free
    .venv/bin/python -m loop.last_try --real       costs money, at most $3

The normal loop rules apply. It starts with a fix for the failure saved in the last
run, so no round is spent on code that is already known to fail. After each round it
prints the messages of the two cases that a person should read.
"""

import argparse
import os
import shutil
import tempfile
from pathlib import Path

from harness.run_case import PROJECT
from loop import loop
from loop.coding_agent import claude_code, stand_in
from loop.person_fix import run_of_the_case, show_messages
from loop.report import write_report
from scoring.outcome import check_run

COPIES = PROJECT.parent / "evalaudit-loop"
FAILED_IN = PROJECT / "runs" / "loop-1-person" / "round-02"
CASE = "O3"
FIXES_BEFORE, MORE_FIXES = 8, 2
LIMIT_USD = 3.00


class LastTry(loop.Loop):
    def keep(self, new_code, number):
        super().keep(new_code, FIXES_BEFORE + number)

    def next_round(self):
        result = super().next_round()
        for case_id in ("F09", CASE):
            show_messages(self.folder / self.state["rounds"][-1]["folder"], case_id)
        return result

    def run(self):
        loop.MAX_FIXES = MORE_FIXES
        if not self.state["fixes"]:
            run_folder = run_of_the_case(FAILED_IN, CASE)
            if problem := self.next_fix(CASE, write_report(run_folder, check_run(run_folder))):
                return self.stop(problem)
        return super().run()


def main(arguments=None):
    parser = argparse.ArgumentParser(description="The loop's last try.")
    kind = parser.add_mutually_exclusive_group(required=True)
    kind.add_argument("--pretend", action="store_true", help="stand-in AIs, free")
    kind.add_argument("--real", action="store_true", help="use the real AIs. This costs money")
    if parser.parse_args(arguments).pretend:
        print("PRETEND: stand-in AIs, pretend money. Nothing is spent.\n")
        with tempfile.TemporaryDirectory() as folder:
            shutil.copytree(COPIES / "loop-1-person", Path(folder) / "agent")
            run_round = loop.round_with("scripted", script_for=lambda case_id: "good")
            return LastTry(Path(folder) / "loop", Path(folder) / "agent", LIMIT_USD, run_round, stand_in).run()

    if missing := [n for n in ("CODING_MODEL_ID", "MODEL_ID", "AWS_PROFILE", "AWS_REGION") if not os.environ.get(n)]:
        parser.error(f"these settings are missing: {', '.join(missing)}")
    if not shutil.which(os.environ.get("CLAUDE_BIN") or "claude"):
        parser.error("Claude Code was not found. Set CLAUDE_BIN to where it is")
    if not loop.signed_in():
        parser.error("the AWS sign-in has expired")
    copy = COPIES / "loop-1-last"
    if not copy.exists():
        shutil.copytree(COPIES / "loop-1-person", copy)
    return LastTry(PROJECT / "runs" / "loop-1-last", copy, LIMIT_USD, loop.round_with(os.environ["MODEL_ID"]),
                   claude_code, signed_in=loop.signed_in).run()


if __name__ == "__main__":
    main()
