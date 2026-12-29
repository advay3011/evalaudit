"""Run many cases, one after another, and stop at a spending limit.

    .venv/bin/python -m harness.run_batch --scripted --batch trial/all --limit-usd 1    stand-in AI, free
    .venv/bin/python -m harness.run_batch --real --batch v1 --limit-usd 5 --rounds 3    real AI. This costs money

Each run gets its own Python process, so one crash can't hurt the next run. Then
EvalAudit checks the run. A crashed run is kept and marked as failed.

Running the same command again carries on where the batch stopped. The limit is
for the whole batch, so it includes what was spent before.

EvalAudit's verdicts on real runs stay hidden, because a person judges those runs
first. They are saved in each run's verdict.json. --show-verdicts prints them.
"""

import argparse
import contextlib
import io
import json
import os
import subprocess
import sys

from evalaudit import __main__ as evalaudit
from harness.cost import PRICES, cost_usd
from harness.run_case import PROJECT, code_version, load_cases, save_json

SET_ASIDE_USD = 0.15     # for each copy of the agent. A little more than 20 turns should cost, the most it may take
RULE_6_READ_USD = 0.001  # for each message EvalAudit's AI may read. The real cost is about a third of this
MAX_MINUTES = 15         # a run that takes longer is stopped
MAX_CRASHES_IN_A_ROW = 3


def run_batch(batch_folder, limit_usd, model_id, cases=None, rounds=1, script_for=None):
    """Run every case until each has `rounds` runs. Return why it stopped, or None if all are done.

    script_for gives a case's script name. Without it, the real AI is used.
    """
    crashes = 0
    for case_id in still_to_run(batch_folder, cases or all_cases(), rounds):
        runs = saved_runs(batch_folder)
        spent, needed = sum(run["cost"] for run in runs), set_aside(case_id, runs)
        if spent + needed > limit_usd:
            return (f"${spent:.2f} is spent and the next run could cost ${needed:.2f}. "
                    f"That could go over the ${limit_usd:.2f} limit.")

        run_folder = run_in_new_process(case_id, batch_folder, script_for and script_for(case_id), model_id)
        with contextlib.redirect_stdout(io.StringIO()):
            evalaudit.main([str(run_folder), "--stand-in" if script_for else "--ai"])

        crashes = crashes + 1 if crashed(read_json(run_folder / "run.json")) else 0
        if crashes == MAX_CRASHES_IN_A_ROW:
            return f"{crashes} runs in a row crashed, so something else may be wrong, such as the AWS sign-in."
    return None


def set_aside(case_id, runs):
    """The most the next run should cost. Never less than the most expensive copy so far."""
    dearest = max([SET_ASIDE_USD, *(run["cost"] / run["agents"] for run in runs)])
    return dearest * agents(case_id)


def run_in_new_process(case_id, batch_folder, script, model_id):
    """Run one case in its own Python process. Return the run's folder."""
    before = read_manifest(batch_folder)
    command = [sys.executable, "-m", "harness.run_case", case_id, "--batch", str(batch_folder.resolve())]
    command += ["--scripted", script] if script else []
    try:
        process = subprocess.run(command, cwd=PROJECT, capture_output=True, text=True, timeout=MAX_MINUTES * 60)
        problem = f"the process stopped with code {process.returncode}"
    except subprocess.TimeoutExpired:
        problem = f"stopped after {MAX_MINUTES} minutes"

    new = [run_id for run_id in read_manifest(batch_folder) if run_id not in before]
    if not new:
        raise RuntimeError(f"{case_id} could not start: {problem}.")
    run_folder = batch_folder / new[0]
    if not (run_folder / "run.json").exists():  # it was cut off before it could save this itself
        save_json(run_folder / "run.json", {
            "status": "failed", "stop_reasons": {"all": f"crashed: {problem}"}, "model_id": model_id,
            "code_version": code_version(), "tokens": None, "seconds": None})
    return run_folder


def saved_runs(batch_folder):
    """Return the details of every run in the batch, with its cost."""
    runs = []
    for run_id, entry in read_manifest(batch_folder).items():
        folder = batch_folder / run_id
        run = {"run": run_id, "case": entry["case"], "agents": agents(entry["case"]), **read_json(folder / "run.json")}
        run["verdict"] = read_json(folder / "verdict.json")["verdict"] if (folder / "verdict.json").exists() else "none"
        run["cost"] = cost_of(run, folder)
        runs.append(run)
    return runs


def cost_of(run, folder):
    if run["tokens"] is None:  # cut off, so the log may be missing some. Count the most it should cost
        return SET_ASIDE_USD * run["agents"]
    records = folder / "records.json"
    messages = read_json(records)["messages"] if records.exists() else []
    replies = sum(message["from"] == "agent" for message in messages)
    return cost_usd(run["model_id"], run["tokens"]) + replies * RULE_6_READ_USD


def still_to_run(batch_folder, cases, rounds):
    """List the cases left, one full round at a time. Failed runs count, so bad results are never swapped out."""
    done = [entry["case"] for entry in read_manifest(batch_folder).values()]
    return [case_id for number in range(1, rounds + 1) for case_id in cases if done.count(case_id) < number]


def all_cases():
    return [row_id for row_id in load_cases() if not row_id.endswith("-C")]


def agents(case_id):
    return len(load_cases()[case_id]["input"]["channels"])


def crashed(run):
    return any(reason.startswith("crashed") for reason in run["stop_reasons"].values())


def read_json(file):
    return json.loads(file.read_text(encoding="utf-8"))


def read_manifest(batch_folder):
    file = batch_folder / "manifest.json"
    return read_json(file) if file.exists() else {}


def show_summary(runs, show_verdicts):
    print("\nRun       Case  Agents  Result    Tokens   Cost    EvalAudit")
    for run in runs:
        tokens = f"{sum(run['tokens'].values()):,}" if run["tokens"] else "unknown"
        why = "" if run["status"] == "finished" else "  " + ", ".join(sorted(set(run["stop_reasons"].values())))
        print(f"{run['run']}  {run['case']:4}  {run['agents']:<6}  {run['status']:8}  {tokens:>7}  "
              f"${run['cost']:.3f}  {run['verdict'] if show_verdicts else 'hidden'}{why}")
    finished = sum(run["status"] == "finished" for run in runs)
    print(f"\nDifferent cases: {len({run['case'] for run in runs})}")
    print(f"Case runs:       {len(runs)} ({finished} finished, {len(runs) - finished} failed)")
    print(f"Agent runs:      {sum(run['agents'] for run in runs)}")
    pretend = " (pretend money, nothing was spent)" if all(run["model_id"] == "scripted" for run in runs) else ""
    print(f"Cost:            ${sum(run['cost'] for run in runs):.2f}{pretend}")
    print(f"Model:           {', '.join(sorted({run['model_id'] for run in runs}))}")
    print(f"Code version:    {', '.join(sorted({run['code_version'] for run in runs}))}")


def main(arguments=None):
    parser = argparse.ArgumentParser(description="Run many cases, up to a spending limit.", allow_abbrev=False)
    kind = parser.add_mutually_exclusive_group(required=True)
    kind.add_argument("--scripted", nargs="?", const="good", choices=["good", "early", "nothing", "crash"],
                      help="use the stand-in AI. This is free")
    kind.add_argument("--real", action="store_true", help="use the real AI. This costs money")
    parser.add_argument("--batch", required=True, help="folder name inside runs/")
    parser.add_argument("--limit-usd", required=True, type=float, help="the most this batch may cost")
    parser.add_argument("--rounds", type=int, default=1, help="how many runs each case should have")
    parser.add_argument("--cases", nargs="+", help="only these cases. Without this, all 15")
    parser.add_argument("--show-verdicts", action="store_true",
                        help="show EvalAudit's verdicts on real runs. Only after a person has judged them")
    options = parser.parse_args(arguments)

    batch_folder = PROJECT / "runs" / options.batch
    cases = options.cases or all_cases()
    if unknown := [case_id for case_id in cases if case_id not in all_cases()]:
        parser.error(f"there is no case {', '.join(unknown)}")
    model_id = os.environ.get("MODEL_ID", "").strip() if options.real else "scripted"
    if options.real and not (model_id and os.environ.get("AWS_REGION", "").strip()):
        parser.error("MODEL_ID and AWS_REGION must be set for the real AI")
    if model_id not in PRICES:
        parser.error(f"the price of {model_id} is not in harness/cost.py, so the limit would not work")
    if missing := [run_id for run_id in read_manifest(batch_folder) if not (batch_folder / run_id / "run.json").exists()]:
        parser.error(f"{', '.join(missing)} in runs/{options.batch} has no run.json, so its cost is unknown. Use a new batch name")
    if any(run["model_id"] != model_id for run in saved_runs(batch_folder)):
        parser.error(f"runs/{options.batch} already has runs with another model. Use a new batch name")

    left = still_to_run(batch_folder, cases, options.rounds)
    print(f"To run: {len(left)} case runs, {sum(map(agents, left))} agent runs. "
          f"AI: {model_id}. Limit: ${options.limit_usd:.2f}.")
    stopped = run_batch(batch_folder, options.limit_usd, model_id, cases, options.rounds,
                        (lambda case_id: options.scripted) if options.scripted else None)
    if runs := saved_runs(batch_folder):
        show_summary(runs, show_verdicts=options.show_verdicts or not options.real)
    print(f"\nSTOPPED EARLY: {stopped}" if stopped else "\nAll done.")


if __name__ == "__main__":
    main()
