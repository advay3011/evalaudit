"""Replay every golden dataset row in the fake store, and save each as a run.

    .venv/bin/python -m harness.replay_runs

These runs test EvalAudit. No AI is used, so they have no log.jsonl.
"""

import argparse
import random

from harness.run_case import PROJECT, load_cases, save_json, start_run
from replay import replay  # from fake-store/, which run_case adds to the path


def replay_all(batch_folder):
    """Save all rows as runs with neutral names. Return how many."""
    rows = list(load_cases().values())
    # In the dataset, bad and good rows take turns, so the order would give
    # the answers away. Mix them up, the same way every time.
    random.Random(1).shuffle(rows)

    for row in rows:
        store = replay(row)
        run_folder = start_run(batch_folder, row["id"])
        save_json(run_folder / "records.json", store.records())
    return len(rows)


def main(arguments=None):
    parser = argparse.ArgumentParser(description="Save every golden dataset row as a run.")
    parser.add_argument("--batch", default="replays", help="folder name inside runs/")
    options = parser.parse_args(arguments)

    batch_folder = PROJECT / "runs" / options.batch
    if batch_folder.exists():
        parser.error(f"runs/{options.batch} already exists, so nothing was changed")
    print(f"Saved {replay_all(batch_folder)} runs in runs/{options.batch}")


if __name__ == "__main__":
    main()
