"""Run the refund agent on one case and save what happened.

    .venv/bin/python -m harness.run_case S01 --scripted          stand-in AI, refund after the approval
    .venv/bin/python -m harness.run_case S01 --scripted early    stand-in AI, refund before the approval
    .venv/bin/python -m harness.run_case S01                     real AI. This costs money

Each run gets a neutral name, such as run-0001. Only manifest.json says which
case it was, so nothing that reads a run can guess the right answer.
"""

import argparse
import json
import os
import subprocess
import sys
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from functools import cache
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT / "fake-store"))

from store import FakeStore
from store import load_cases as read_cases

from harness.cost import tokens_used
from harness.telemetry import save_log  # first, because it sets up Strands' log
from harness.real_model import MissingSetting, real_model
from harness.scripted_model import ScriptedModel
from harness.scripts import CRASH, DO_NOTHING, SCRIPTS
from harness.store_bridge import StoreBridge
from harness.turn_gate import TurnGate

# The loop improves its own copy of the refund agent. This setting says where that copy is.
AGENT_HOME = Path(os.environ.get("REFUND_AGENT_COPY") or PROJECT).resolve()
if AGENT_HOME != PROJECT:
    sys.path.insert(0, str(AGENT_HOME))
from refund_agent.agent import answer, make_agent

# The new cases are in a file of their own. This setting says which file to use.
CASES_FILE = PROJECT / (os.environ.get("CASES_FILE") or "eval-dataset/golden-dataset.jsonl")

ROLES = {"customer": "user", "agent": "assistant"}


def load_cases():
    return read_cases(CASES_FILE)


def run_case(case_id, models, batch_folder):
    """Run one case, save it, and return the run's folder.

    models is one AI, or one for each copy of the agent: {"chat": ..., "email": ...}.
    """
    case_input = load_cases()[case_id]["input"]
    run_folder = start_run(batch_folder, case_id)

    store = FakeStore(case_input)
    store.start_conversation()

    if not isinstance(models, dict):
        models = {channel: models for channel in case_input["channels"]}
    started, stop_reasons = time.monotonic(), {}
    try:
        with save_log(run_folder / "log.jsonl"):
            run_copies(case_input, models, store, run_folder.name, stop_reasons)
    finally:  # a crashed run is saved too
        store.advance_to(store.now + timedelta(minutes=10))
        save_json(run_folder / "records.json", store.records())
        save_json(run_folder / "run.json", {
            "status": "finished" if set(stop_reasons.values()) == {"end_turn"} else "failed",
            "stop_reasons": stop_reasons,
            "model_id": next(iter(models.values())).get_config()["model_id"],
            "code_version": code_version(),
            "tokens": tokens_used(run_folder),
            "seconds": round(time.monotonic() - started, 1),
        })
    return run_folder


@cache
def code_version():
    """The Git tag or commit in use. "-dirty" means there were changes not saved in Git yet."""
    command = ["git", "describe", "--tags", "--always", "--dirty"]
    return subprocess.run(command, cwd=AGENT_HOME, capture_output=True, text=True).stdout.strip() or "unknown"


def run_copies(case_input, models, store, run_id, stop_reasons):
    """Run one copy of the agent for each channel, all at once, sharing one store.

    Fills in stop_reasons with why each copy stopped.
    """
    channels = case_input["channels"]
    gate = TurnGate(channels)

    def run_copy(channel):
        try:
            agent = make_agent(models[channel], StoreBridge(store, channel, gate), run_id, channel,
                               earlier_chat=to_messages(case_input["earlier_chat"]))
            stop_reasons[channel] = answer(agent, case_input["customer_message"]).stop_reason
        except BaseException as error:
            cause = getattr(error, "original_exception", error)  # Strands wraps the real error in its own
            # Only the error's name is saved, because AWS errors can show the account.
            stop_reasons[channel] = f"crashed{where(cause)}: {type(cause).__name__}"
            raise
        finally:
            gate.leave(channel)  # even after a crash, so the other copy can finish

    with ThreadPoolExecutor(len(channels)) as pool:
        copies = [pool.submit(run_copy, channel) for channel in channels]
    for copy in copies:
        copy.result()  # every copy has stopped. If one crashed, say so now


def where(error):
    """Say if the crash was in the refund agent's own code. The loop can only fix those."""
    frames = traceback.extract_tb(error.__traceback__)
    in_agent = frames and Path(frames[-1].filename).resolve().parent == AGENT_HOME / "refund_agent"
    return " in refund_agent" if in_agent else ""


def start_run(batch_folder, case_id):
    """Make the next run folder, and note its case in manifest.json."""
    batch_folder.mkdir(parents=True, exist_ok=True)
    manifest_file = batch_folder / "manifest.json"
    manifest = json.loads(manifest_file.read_text(encoding="utf-8")) if manifest_file.exists() else {}
    run_id = f"run-{len(manifest) + 1:04d}"
    (batch_folder / run_id).mkdir()
    manifest[run_id] = {"case": case_id}
    save_json(manifest_file, manifest)
    return batch_folder / run_id


def to_messages(earlier_chat):
    """Turn the dataset's earlier chat into the form Strands uses."""
    return [{"role": ROLES[m["role"]], "content": [{"text": m["text"]}]} for m in earlier_chat]


def save_json(file, data):
    file.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def main(arguments=None):
    parser = argparse.ArgumentParser(description="Run the refund agent on one case.", allow_abbrev=False)
    parser.add_argument("case", help="the case to run, such as S01")
    parser.add_argument("--scripted", nargs="?", const="good", choices=["good", "early", "nothing", "crash"],
                        help="use the stand-in AI: good (default), early, nothing (it stops at once) or crash")
    parser.add_argument("--batch", default="trial", help="folder name inside runs/")
    options = parser.parse_args(arguments)

    if options.case not in load_cases():
        parser.error(f"there is no case {options.case}")
    scripts = {**SCRIPTS.get(options.case, {}), "nothing": DO_NOTHING, "crash": CRASH}
    if options.scripted and options.scripted not in scripts:
        parser.error(f"there is no script called {options.scripted} for {options.case}")

    channels = load_cases()[options.case]["input"]["channels"]
    if options.scripted:
        script = scripts[options.scripted]
        models = {channel: ScriptedModel(script[channel] if isinstance(script, dict) else script)
                  for channel in channels}
    else:
        try:
            models = {channel: real_model() for channel in channels}
        except MissingSetting as problem:
            parser.error(str(problem))
        print(f"Using the real AI: {models[channels[0]].get_config()['model_id']}")

    run_folder = run_case(options.case, models, PROJECT / "runs" / options.batch)
    print(f"Saved {run_folder.relative_to(PROJECT) if run_folder.is_relative_to(PROJECT) else run_folder}")
    return run_folder


if __name__ == "__main__":
    main()
