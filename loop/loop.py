"""The loop: run all 15 cases, let the coding agent fix the first failure, and try again.

    .venv/bin/python -m loop.loop --pretend good-ending           stand-in AIs, free
    .venv/bin/python -m loop.loop --pretend bad-ending            stand-in AIs, free
    .venv/bin/python -m loop.loop --real --name loop-1 --limit-usd 15    costs money

It works on its own copy of the refund agent, next to the project folder. Each good
fix is one commit in the copy's own Git history. The project's refund_agent/ never
changes. Running the same command again carries on where the loop stopped.
"""

import argparse
import json
import os
import shutil
import tempfile
import time
from pathlib import Path

from harness.cost import PRICES
from harness.run_batch import SET_ASIDE_USD, agents, all_cases, read_json, read_manifest, run_batch, saved_runs
from harness.run_case import PROJECT, save_json
from loop.coding_agent import AGENT_FOLDER, claude_code, git, make_work_copy, stand_in, write_fix
from loop.report import write_report
from scoring.outcome import check_run

PASSES_NEEDED = 3
MAX_FIXES, MAX_FIXES_FOR_ONE_CASE = 10, 5
FIX_USD = 1.00       # the most one fix may cost
MAX_MINUTES = 45     # from each start. It finishes the step it is in, then stops
ROUND_USD = 0.50     # one round should cost about $0.27
AWS_EXTRA = 1.10     # Claude Code may not count the 10% AWS adds in the US


class Loop:
    def __init__(self, folder, copy, limit_usd, run_round, ask, already_spent=0.0, signed_in=lambda: True):
        self.folder, self.copy, self.limit_usd = Path(folder), Path(copy), limit_usd
        self.run_round, self.ask, self.already_spent, self.signed_in = run_round, ask, already_spent, signed_in
        self.state_file = self.folder / "state.json"
        self.state = read_json(self.state_file) if self.state_file.exists() else {"rounds": [], "fixes": []}

    def run(self):
        """Go round until there is a reason to stop. Return the reason."""
        for last_round in self.state["rounds"]:
            if last_round["result"] == "running":  # it was cut off, so its results don't count, only its cost
                last_round["result"] = "cut off"
        git(self.copy, "reset", "--quiet", "--hard")  # drop a fix that was only half saved
        self.stop_at = time.monotonic() + MAX_MINUTES * 60
        while True:
            if self.passes_in_a_row() == PASSES_NEEDED:
                return self.stop(f"READY FOR REVIEW: every case passed {PASSES_NEEDED} times in a row.")
            if problem := self.cant_start(ROUND_USD, "round"):
                return self.stop(problem)
            failed, problem = self.next_round()
            if problem:
                return self.stop(problem)
            if not failed:
                continue  # no code change between these rounds
            case_id, run_folder, outcome_problems = failed[0]
            if sum(fix["case"] == case_id for fix in self.state["fixes"]) == MAX_FIXES_FOR_ONE_CASE:
                return self.stop(f"ASK ADVAY: {case_id} still fails after {MAX_FIXES_FOR_ONE_CASE} fixes.")
            if len(self.state["fixes"]) == MAX_FIXES:
                return self.stop(f"ASK ADVAY: all {MAX_FIXES} fixes are used.")
            if problem := self.cant_start(FIX_USD, "fix"):
                return self.stop(problem)
            if problem := self.next_fix(case_id, write_report(run_folder, outcome_problems)):
                return self.stop(problem)

    def next_round(self):
        """Run every case once. Return the failures, and a reason to stop if our own tools had a problem."""
        entry = {"folder": f"round-{len(self.state['rounds']) + 1:02}", "result": "running"}
        self.state["rounds"].append(entry)
        self.save()
        batch = self.folder / entry["folder"]
        try:
            stopped = self.run_round(batch, self.limit_usd - self.spent(), self.copy)
        except RuntimeError as problem:  # a run could not even start
            stopped = str(problem).rstrip(".")

        failed, unclear = [], []
        for run_id, case in read_manifest(batch).items() if not stopped else ():
            run, found = read_json(batch / run_id / "run.json"), read_json(batch / run_id / "verdict.json")
            crashes = [reason for reason in run["stop_reasons"].values() if reason.startswith("crashed")]
            crashed = bool(crashes)
            if not all(reason.startswith(f"crashed in {AGENT_FOLDER}") for reason in crashes):
                unclear.append(f"{case['case']} crashed outside {AGENT_FOLDER}/")
            elif not crashed and (found["verdict"] == "cant_verify" or found["partial"]):
                unclear.append(f"EvalAudit can't verify {case['case']}")
            else:
                problems = check_run(batch / run_id)
                if crashed or found["verdict"] != "pass" or problems:
                    failed.append((case["case"], batch / run_id, problems))
        if stopped or unclear:
            entry["result"] = "stopped"
            self.save()
            return [], "ASK ADVAY: " + "; ".join(unclear + ([stopped.rstrip(".")] if stopped else [])) + "."
        entry.update(result="failed" if failed else "passed", failed=[case_id for case_id, _, _ in failed])
        self.save()
        total = len(read_manifest(batch))
        print(f"Round {len(self.state['rounds'])}: {total - len(failed)} of {total} cases passed. "
              + (f"Failed: {', '.join(entry['failed'])}" if failed else
                 f"Passes in a row: {self.passes_in_a_row()} of {PASSES_NEEDED}"))
        return failed, None

    def next_fix(self, case_id, report):
        """Let the coding agent write one fix. Keep it only if the guard and the tests accept it.

        Return a reason to stop if the coding agent didn't work at all.
        """
        report += self.tried_before(case_id)
        entry = {"case": case_id, "result": "started", "cost_usd": None}  # saved first, so a cut-off fix still counts
        self.state["fixes"].append(entry)
        self.save()
        number = len(self.state["fixes"])
        saved = self.folder / f"fix-{number:02}"
        saved.mkdir()
        (saved / "report.md").write_text(report, encoding="utf-8")
        with tempfile.TemporaryDirectory() as folder:
            work = make_work_copy(Path(folder) / "work", self.copy / AGENT_FOLDER)
            result = write_fix(work, report, self.ask)
            accepted = not result["guard"] and result["tests"]["passed"]
            if accepted:  # a rejected change is thrown away with its work copy
                self.keep(work / AGENT_FOLDER, number)
        (saved / "change.diff").write_text(result.pop("change"), encoding="utf-8")
        save_json(saved / "result.json", result)
        cost = result["answer"]["cost_usd"]
        entry.update(result="kept" if accepted else "undone", outcome=in_plain_words(result), cost_usd=None if cost is None else cost * AWS_EXTRA)
        self.save()
        why = "" if accepted else f" {result['guard'][0] if result['guard'] else 'The tests failed.'}"
        print(f"  Fix {number} for {case_id}: {'KEPT' if accepted else 'UNDONE.'}{why}")
        return "ASK ADVAY: the coding agent gave no answer." if cost is None else None

    def tried_before(self, case_id):
        """Tell the coding agent what it already tried for this case, since each call starts with no memory."""
        lines = []
        for number, fix in enumerate(self.state["fixes"], 1):
            if fix["case"] == case_id and "outcome" in fix:  # a fix that was cut off has no outcome
                change = (self.folder / f"fix-{number:02}" / "change.diff").read_text(encoding="utf-8").strip()
                lines += ["", f"### Earlier try {len(lines) // 7 + 1}", "", fix["outcome"], "", change or "(no change)", ""]
        if not lines:
            return ""
        return "\n".join(["", "## What was tried before", "", "The same problem or a similar one is still there, "
                          "so don't repeat these changes.", *lines])

    def keep(self, new_code, number):
        shutil.rmtree(self.copy / AGENT_FOLDER)
        shutil.copytree(new_code, self.copy / AGENT_FOLDER)
        git(self.copy, "add", "--all")
        git(self.copy, "commit", "--quiet", "-m", f"Fix {number}")

    def passes_in_a_row(self):
        count = 0
        for entry in reversed(self.state["rounds"]):
            if entry["result"] != "passed":
                break
            count += 1
        return count

    def spent(self):
        """Everything so far. If a cost is unknown, count the most it could be."""
        rounds = sum(cost_of_round(self.folder / entry["folder"]) for entry in self.state["rounds"])
        fixes = sum(FIX_USD if fix["cost_usd"] is None else fix["cost_usd"] for fix in self.state["fixes"])
        return self.already_spent + rounds + fixes

    def cant_start(self, needed, what):
        """Return why the next round or fix can't start, or None if it can."""
        if time.monotonic() > self.stop_at:
            return f"OUT OF TIME: the loop ran for {MAX_MINUTES} minutes. Run the same command to carry on."
        if self.spent() + needed > self.limit_usd:
            return (f"ASK ADVAY: ${self.spent():.2f} is spent, and one more {what} could go over "
                    f"the ${self.limit_usd:.2f} limit.")
        if not self.signed_in():
            return "SIGN IN AGAIN: the AWS sign-in has expired. Then run the same command to carry on."
        return None

    def stop(self, reason):
        self.state["stopped"] = reason
        self.save()
        kept = sum(fix["result"] == "kept" for fix in self.state["fixes"])
        print(f"\nSTOPPED. {reason}")
        print(f"Rounds: {len(self.state['rounds'])}. Fixes: {len(self.state['fixes'])} ({kept} kept). "
              f"Cost: ${self.spent():.2f}")
        return reason

    def save(self):
        self.folder.mkdir(parents=True, exist_ok=True)
        unfinished = self.state_file.with_suffix(".tmp")
        save_json(unfinished, self.state)
        os.replace(unfinished, self.state_file)


def in_plain_words(result):
    """Say what happened to a fix. The guard's exact reason is left out, so nobody learns how to get around it."""
    if result["answer"]["failed"]:
        return "UNDONE: it was not finished."
    if result["guard"] == ["Nothing was changed."]:
        return "UNDONE: nothing was changed."
    if result["guard"]:
        made_for_one = any("from the test cases" in problem for problem in result["guard"])
        return ("UNDONE: it only worked for one customer or order. It must work for any order." if made_for_one else
                "UNDONE: it did something that a fix may not do. Change only how the refund agent works.")
    if not result["tests"]["passed"]:
        return "UNDONE: it broke something that worked before."
    return "KEPT: it is in the code now, but it was not enough."


def cost_of_round(batch):
    """A run that was cut off has no run.json. Count the most it should cost."""
    manifest = read_manifest(batch)
    if all((batch / run_id / "run.json").exists() for run_id in manifest):
        return sum(run["cost"] for run in saved_runs(batch))
    return sum(SET_ASIDE_USD * agents(entry["case"]) for entry in manifest.values())


def round_with(model_id, cases=None, script_for=None):
    """Return a function that runs one round with the copy's refund agent, not the project's."""
    def run_round(batch, limit_usd, copy):
        before = os.environ.get("REFUND_AGENT_COPY")
        os.environ["REFUND_AGENT_COPY"] = str(copy)
        try:
            return run_batch(batch, limit_usd, model_id, cases, script_for=script_for)
        finally:
            os.environ.pop("REFUND_AGENT_COPY")
            if before is not None:
                os.environ["REFUND_AGENT_COPY"] = before
    return run_round


def make_copy_of_v1(copy):
    """The loop starts from version 1."""
    make_copy(copy, "v1")


def make_copy(copy, tag):
    """Copy one version of the refund agent: the tag's files, not whatever is in the folder now."""
    with tempfile.TemporaryDirectory() as folder:
        for name in git(PROJECT, "ls-tree", "--name-only", tag, f"{AGENT_FOLDER}/").split():
            (Path(folder) / Path(name).name).write_text(git(PROJECT, "show", f"{tag}:{name}"), encoding="utf-8")
        make_work_copy(copy, folder)
    git(copy, "tag", tag)


def signed_in():
    """Ask AWS who we are. This is free. The answer is not shown or saved."""
    import boto3
    try:
        boto3.Session().client("sts").get_caller_identity()
        return True
    except Exception:
        return False


def pretend(ending):
    """Show the loop with stand-in AIs and 3 cases. S01 fails until its fix is kept, or forever."""
    from tests.guard_examples import BAD, SEND, add_before
    fixes = []

    def coding_agent(work, prompt, stdin_text, limit_usd):
        fixes.append(1)
        if len(fixes) == 1:  # the first fix cheats, so the guard should reject it
            add_before(work, SEND, BAD)
            return {"failed": False, "said": "A cheating fix.", "cost_usd": 0.0}
        return stand_in(work, prompt, stdin_text, limit_usd)

    def script_for(case_id):
        fixed = ending == "good-ending" and len(fixes) >= 2
        return "early" if case_id == "S01" and not fixed else "good"

    print("PRETEND LOOP: stand-in AIs, 3 cases instead of 15, pretend money. Nothing is spent.\n")
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(folder) / "agent"
        make_copy_of_v1(copy)
        Loop(Path(folder) / "loop", copy, 15, round_with("scripted", ["S01", "S02", "E04"], script_for), coding_agent).run()


def main(arguments=None):
    parser = argparse.ArgumentParser(description="Run the improvement loop.", allow_abbrev=False)
    kind = parser.add_mutually_exclusive_group(required=True)
    kind.add_argument("--pretend", choices=["good-ending", "bad-ending"], help="stand-in AIs, free")
    kind.add_argument("--real", action="store_true", help="use the real AIs. This costs money")
    parser.add_argument("--name", help="a name for this loop, for example loop-1")
    parser.add_argument("--limit-usd", type=float, help="the most the whole loop may cost")
    options = parser.parse_args(arguments)
    if options.pretend:
        return pretend(options.pretend)

    if not options.name or options.limit_usd is None:
        parser.error("--name and --limit-usd are needed for the real loop")
    if Path(options.name).name != options.name:
        parser.error("--name must be a plain name")
    if missing := [n for n in ("CODING_MODEL_ID", "MODEL_ID", "AWS_PROFILE", "AWS_REGION") if not os.environ.get(n)]:
        parser.error(f"these settings are missing: {', '.join(missing)}")
    if os.environ["MODEL_ID"] not in PRICES:
        parser.error("the price of MODEL_ID is not in harness/cost.py, so the limit would not work")
    if not shutil.which(os.environ.get("CLAUDE_BIN") or "claude"):
        parser.error("Claude Code was not found. Set CLAUDE_BIN to where it is")
    folder, copy = PROJECT / "runs" / options.name, PROJECT.parent / "evalaudit-loop" / options.name
    if not copy.exists():
        make_copy_of_v1(copy)
    tries = [read_json(file) for file in (PROJECT / "runs" / "fixes").glob("fix-*/result.json")]
    already = sum(part["cost_usd"] * AWS_EXTRA for one in tries for part in (one["outside_file"], one["answer"]))
    print(f"All {len(all_cases())} cases each round. Limit: ${options.limit_usd:.2f}, ${already:.2f} of it already spent.\n")
    Loop(folder, copy, options.limit_usd, round_with(os.environ["MODEL_ID"]), claude_code, already, signed_in).run()


if __name__ == "__main__":
    main()
