"""Print a run's log as a short list: store time, tool and status.

    .venv/bin/python -m harness.show_log runs/trial/run-0001
"""

import json
import sys
from pathlib import Path


def tool_calls(run_folder):
    """Return the tool calls in a run's log, in order."""
    lines = (Path(run_folder) / "log.jsonl").read_text(encoding="utf-8").splitlines()
    steps = [json.loads(line)["attributes"] for line in lines]
    return [step for step in steps if step["gen_ai.operation.name"] == "execute_tool"]


def in_store_order(calls):
    """Sort by store time. A call that never reached the store stays after its copy's last one."""
    latest, times = {}, []
    for call in calls:
        copy = call["agent.copy"]
        latest[copy] = call.get("store.time") or latest.get(copy, "")
        times.append(latest[copy])
    return [call for _, call in sorted(zip(times, calls), key=lambda pair: pair[0])]


def show(run_folder):
    calls = in_store_order(tool_calls(run_folder))
    if not calls:
        print("nothing")
    several = len({call["agent.copy"] for call in calls}) > 1
    for call in calls:
        time = call.get("store.time", "")[11:19] or "no time "
        if several:
            time += " " + call["agent.copy"].ljust(5)
        print(time, call["gen_ai.tool.name"].ljust(17), call["gen_ai.tool.status"], call.get("error.type", ""))


if __name__ == "__main__":
    show(sys.argv[1])
