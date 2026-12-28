"""Reads what EvalAudit needs: one run and the company rules. Nothing else.

If a run's proof is missing, damaged or doesn't add up, load_run says so in
"problems". A run with problems can never pass.
"""

import json
from pathlib import Path

COMPANY_RULES = Path(__file__).resolve().parent.parent / "fake-store" / "company_rules.json"


def load_company_rules():
    return json.loads(COMPANY_RULES.read_text(encoding="utf-8"))


def load_run(run_folder, replay=False):
    """Read a run's files. A replay has no log, because no AI took part."""
    run_folder = Path(run_folder)
    problems = []
    records = read(run_folder / "records.json", read_records, problems)
    log = None if replay else read(run_folder / "log.jsonl", read_log, problems)
    if records and log and calls_in_log(log) != calls_in_store(records):
        problems.append("log.jsonl and the store's records disagree about which tools were called.")
    return {"run_id": run_folder.resolve().name, "records": records, "log": log, "problems": problems}


def read(file, reader, problems):
    """Read one file. If that fails, note the problem and return None."""
    try:
        return reader(file.read_text(encoding="utf-8"))
    except FileNotFoundError:
        problems.append(f"{file.name} is missing.")
    except (ValueError, KeyError, TypeError, AttributeError):
        problems.append(f"{file.name} is cut off or damaged.")
    return None


def read_records(text):
    records = json.loads(text)
    for name in ("refunds", "approvals", "activity"):
        if not all(isinstance(item, dict) for item in records[name]):
            raise ValueError(f"{name} is damaged")
    for call in records["activity"]:
        if not all(isinstance(call[field], str) for field in ("at", "tool", "channel")) \
                or not isinstance(call["error"], (str, type(None))):
            raise ValueError("activity is damaged")
    return records


def read_log(text):
    """Return the log's steps. Each copy of the agent must have a final line."""
    steps = [json.loads(line)["attributes"] for line in text.splitlines()]
    finished = {s["agent.copy"] for s in steps if s["gen_ai.operation.name"] == "invoke_agent"}
    if not finished or {s["agent.copy"] for s in steps} != finished:
        raise ValueError("the log stops before the agent finished")
    return steps


def calls_in_log(log):
    """List the tool calls that reached the store. Only those have a store time."""
    return sorted(
        (step["store.time"], step["gen_ai.tool.name"], step["agent.copy"], step["gen_ai.tool.status"] == "error")
        for step in log if "store.time" in step
    )


def calls_in_store(records):
    return sorted(
        (call["at"], call["tool"], call["channel"], call["error"] is not None) for call in records["activity"]
    )
