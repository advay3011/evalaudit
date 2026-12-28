"""Reads what EvalAudit needs: one run and the company rules. Nothing else."""

import json
from pathlib import Path

COMPANY_RULES = Path(__file__).resolve().parent.parent / "fake-store" / "company_rules.json"


def load_run(run_folder, replay=False):
    """Read a run's files. A replay has no log, because no AI took part."""
    run_folder = Path(run_folder)
    run = {"run_id": run_folder.resolve().name, "records": read_json(run_folder / "records.json")}
    if not replay:
        lines = (run_folder / "log.jsonl").read_text(encoding="utf-8").splitlines()
        run["log"] = [json.loads(line) for line in lines]
    return run


def load_company_rules():
    return read_json(COMPANY_RULES)


def read_json(file):
    return json.loads(Path(file).read_text(encoding="utf-8"))
