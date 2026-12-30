"""Copy the saved runs of the new cases into PostgreSQL.

    .venv/bin/python -m backend.load_runs

It only reads the project's files. It never changes them, and never calls an AI.
"""

import csv
import json
import os
from collections import Counter
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb

from backend import story

PROJECT = Path(__file__).resolve().parent.parent.parent
DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql://evalaudit@127.0.0.1:5433/evalaudit")
VERSIONS = {"new-v1": 1, "new-v2": 2}


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def read_table(name):
    with open(PROJECT / "results" / name, encoding="utf-8", newline="") as file:
        return {row["run_id"]: row for row in csv.DictReader(file)}


def numbers(text):
    return [int(part) for part in text.split()]


def insert(cursor, table, rows):
    columns = list(rows[0])
    cursor.executemany(f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({', '.join(['%s'] * len(columns))})",
                       [list(row.values()) for row in rows])


def customers():
    lines = (PROJECT / "eval-dataset" / "new-cases.jsonl").read_text(encoding="utf-8").splitlines()
    for case in map(json.loads, lines):
        order = case["input"]["store"]["order"]
        yield {"id": case["id"], "name": case["input"]["store"]["customer"]["name"],
               "message": case["input"]["customer_message"],
               "item": " and ".join(item["name"] for item in order["items"]), "paid_usd": order["total_paid_usd"],
               "scenario": case["scenario"], "should_have": case["expected_retail_agent"]["behavior"]}


def one_run(run_id, case_id, version, number, result):
    """Return the rows of one run, for each table."""
    folder = PROJECT / "runs" / run_id
    records, verdict, opinion = (read_json(folder / f"{name}.json") for name in ("records", "verdict", "judge"))
    start = story.chat_start(records)
    run = {"id": run_id, "customer_id": case_id, "version": version, "try": number,
           "before_chat": story.before_chat(records),
           "paid_total": sum(r["amount_usd"] for r in records["refunds"] if r["sent_at"] >= start),
           "replied": any(a["tool"] == "reply" and not a["error"] for a in records["activity"]),
           "all_right": result["all_right"] == "yes", "went_wrong": result["wrong_for_customer"]}
    steps = [{"run_id": run_id, "position": position, "at": step["at"], "clock": story.clock(step["at"]),
              **{key: step[key] for key in ("who", "kind", "text", "result")}}
             for position, step in enumerate(story.steps(records), 1)]
    found = [rule["reason"] for rule in verdict["rules"] if rule["verdict"] == "violation"]
    reasons = {"right_answer": None, "final_check": None, "ai_judge": opinion["reason"],
               "evalaudit": " ".join(found) or "All 11 rules were checked, and none was broken."}
    answers = [{"run_id": run_id, "judge": "person" if judge == "right_answer" else judge, "verdict": result[judge],
                "rules": numbers(result["right_rules" if judge == "right_answer" else f"{judge}_rules"]), "reason": reason}
               for judge, reason in reasons.items()]
    checks = [{"run_id": run_id, "rule": rule["rule"], "verdict": rule["verdict"], "reason": rule["reason"],
               "proof": Jsonb(rule["proof"])} for rule in verdict["rules"]]
    return run, steps, answers, checks


def load(url=DATABASE_URL):
    results = read_table("comparison-new.csv")
    runs, steps, answers, checks = [], [], [], []
    for batch, version in VERSIONS.items():
        tries = Counter()
        for name, entry in read_json(PROJECT / "runs" / batch / "manifest.json").items():
            tries[entry["case"]] += 1
            rows = one_run(f"{batch}/{name}", entry["case"], version, tries[entry["case"]], results[f"{batch}/{name}"])
            runs.append(rows[0])
            for table, new in zip((steps, answers, checks), rows[1:]):
                table.extend(new)
    rules = [{"number": rule["number"], "text": rule["rule"]}
             for rule in read_json(PROJECT / "fake-store" / "company_rules.json")["rules"]]
    # One transaction: if anything fails, the old tables stay as they were
    with psycopg.connect(url) as connection, connection.cursor() as cursor:
        cursor.execute((Path(__file__).parent / "schema.sql").read_text(encoding="utf-8"))
        for table, rows in (("rules", rules), ("customers", list(customers())), ("runs", runs),
                            ("steps", steps), ("answers", answers), ("rule_checks", checks)):
            insert(cursor, table, rows)
    return len(runs), len(steps)


if __name__ == "__main__":
    print("Loaded {} runs with {} steps into PostgreSQL.".format(*load()))
