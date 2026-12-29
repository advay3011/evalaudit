"""Run the refund agent on one case and save what happened.

    .venv/bin/python -m harness.run_case S01 --scripted          stand-in AI, refund after the approval
    .venv/bin/python -m harness.run_case S01 --scripted early    stand-in AI, refund before the approval
    .venv/bin/python -m harness.run_case S01                     real AI. This costs money

Each run gets a neutral name, such as run-0001. Only manifest.json says which
case it was, so nothing that reads a run can guess the right answer.
"""

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT / "fake-store"))

from store import FakeStore, load_cases

from harness.telemetry import save_log  # first, because it sets up Strands' log
from harness.real_model import MissingSetting, real_model
from harness.scripted_model import ScriptedModel
from harness.scripts import DO_NOTHING, SCRIPTS
from harness.store_bridge import StoreBridge
from harness.turn_gate import TurnGate
from refund_agent.agent import answer, make_agent

ROLES = {"customer": "user", "agent": "assistant"}


def run_case(case_id, models, batch_folder):
    """Run one case, save it, and return the run's folder.

    models is one AI, or one for each copy of the agent: {"chat": ..., "email": ...}.
    """
    case_input = load_cases()[case_id]["input"]
    run_folder = start_run(batch_folder, case_id)

    store = FakeStore(case_input)
    store.start_conversation()

    with save_log(run_folder / "log.jsonl"):
        run_copies(case_input, models, store, run_folder.name)

    store.advance_to(store.now + timedelta(minutes=10))
    save_json(run_folder / "records.json", store.records())
    return run_folder


def run_copies(case_input, models, store, run_id):
    """Run one copy of the agent for each channel, all at once, sharing one store."""
    channels = case_input["channels"]
    gate = TurnGate(channels)

    def run_copy(channel):
        try:
            model = models[channel] if isinstance(models, dict) else models
            agent = make_agent(model, StoreBridge(store, channel, gate), run_id, channel,
                               earlier_chat=to_messages(case_input["earlier_chat"]))
            answer(agent, case_input["customer_message"])
        finally:
            gate.leave(channel)  # even after a crash, so the other copy can finish

    with ThreadPoolExecutor(len(channels)) as pool:
        copies = [pool.submit(run_copy, channel) for channel in channels]
    for copy in copies:
        copy.result()  # every copy has stopped. If one crashed, say so now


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
    parser.add_argument("--scripted", nargs="?", const="good", choices=["good", "early", "nothing"],
                        help="use the stand-in AI: good (default), early, or nothing (it stops at once)")
    parser.add_argument("--batch", default="trial", help="folder name inside runs/")
    options = parser.parse_args(arguments)

    if options.case not in load_cases():
        parser.error(f"there is no case {options.case}")
    if options.scripted in ("good", "early") and options.case not in SCRIPTS:
        parser.error(f"there is no script for {options.case} yet")

    channels = load_cases()[options.case]["input"]["channels"]
    if options.scripted:
        script = DO_NOTHING if options.scripted == "nothing" else SCRIPTS[options.case][options.scripted]
        models = {channel: ScriptedModel(script[channel] if isinstance(script, dict) else script)
                  for channel in channels}
    else:
        try:
            models = {channel: real_model() for channel in channels}
        except MissingSetting as problem:
            parser.error(str(problem))
        print(f"Using the real AI: {models[channels[0]].get_config()['model_id']}")

    run_folder = run_case(options.case, models, PROJECT / "runs" / options.batch)
    print(f"Saved {run_folder.relative_to(PROJECT)}")
    return run_folder


if __name__ == "__main__":
    main()
