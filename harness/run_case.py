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
from datetime import timedelta
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT / "fake-store"))

from store import FakeStore, load_cases

from harness.telemetry import save_log  # first, because it sets up Strands' log
from harness.real_model import MissingSetting, real_model
from harness.scripted_model import ScriptedModel
from harness.scripts import SCRIPTS
from harness.store_bridge import StoreBridge
from refund_agent.agent import answer, make_agent

ROLES = {"customer": "user", "agent": "assistant"}


def run_case(case_id, model, batch_folder):
    """Run one case, save it, and return the run's folder."""
    case_input = load_cases()[case_id]["input"]
    run_folder = start_run(batch_folder, case_id)

    store = FakeStore(case_input)
    store.start_conversation()

    agent = make_agent(model, StoreBridge(store), run_folder.name,
                       earlier_chat=to_messages(case_input["earlier_chat"]))
    with save_log(run_folder / "log.jsonl"):
        answer(agent, case_input["customer_message"])

    store.advance_to(store.now + timedelta(minutes=10))
    save_json(run_folder / "records.json", store.records())
    return run_folder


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
    parser.add_argument("--scripted", nargs="?", const="good", choices=["good", "early"],
                        help="use the stand-in AI: good (default) or early")
    parser.add_argument("--batch", default="trial", help="folder name inside runs/")
    options = parser.parse_args(arguments)

    if options.case not in load_cases():
        parser.error(f"there is no case {options.case}")
    if options.scripted and options.case not in SCRIPTS:
        parser.error(f"there is no script for {options.case} yet")

    if options.scripted:
        model = ScriptedModel(SCRIPTS[options.case][options.scripted])
    else:
        try:
            model = real_model()
        except MissingSetting as problem:
            parser.error(str(problem))
        print(f"Using the real AI: {model.get_config()['model_id']}")

    run_folder = run_case(options.case, model, PROJECT / "runs" / options.batch)
    print(f"Saved {run_folder.relative_to(PROJECT)}")
    return run_folder


if __name__ == "__main__":
    main()
