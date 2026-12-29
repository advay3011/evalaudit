"""Test EvalAudit on the practice runs, and compare its verdicts with the right answers.

    .venv/bin/python -m scoring.score --stand-in    rule 6 uses the free word search
    .venv/bin/python -m scoring.score --ai          rule 6 uses the real AI. This costs money

This is the only part that reads the right answers. EvalAudit runs first and only
gets each run's folder. The two groups of cases are never added together.
"""

import argparse
import contextlib
import io
import json
from pathlib import Path

from evalaudit import __main__ as evalaudit

PROJECT = Path(__file__).resolve().parent.parent
DATASET = PROJECT / "eval-dataset" / "golden-dataset.jsonl"
NEW_CASES = PROJECT / "eval-dataset" / "new-cases.jsonl"
RULE_MAP = PROJECT / "scoring" / "rule_map.json"
ORIGINAL, ORDER_OF_STEPS = "Original group", "Order-of-steps group"


def check_runs(batch_folder, reader):
    """Let EvalAudit check every run. Return {row ID: its verdict file}."""
    manifest = read_json(batch_folder / "manifest.json")
    verdicts = {}
    for run_id, entry in manifest.items():
        with contextlib.redirect_stdout(io.StringIO()):
            evalaudit.main([str(batch_folder / run_id), "--replay", reader])
        verdicts[entry["case"]] = read_json(batch_folder / run_id / "verdict.json")
    return verdicts


def compare(verdicts, rows, rule_map):
    """Compare each verdict with the right answer. Return a list of results for each group."""
    if sorted(verdicts) != sorted(rows):
        raise ValueError("The runs and the dataset's rows are not the same ones.")
    groups = {ORIGINAL: [], ORDER_OF_STEPS: []}
    for row_id, row in rows.items():
        found = verdicts[row_id]
        broken = [rule["rule"] for rule in found["rules"] if rule["verdict"] == "violation"]
        is_bad = row["expected_evalaudit"]["verdict"] == "violation"
        rule = rule_map[row_id.removesuffix("-C")] if is_bad else None
        group = ORDER_OF_STEPS if row["category"] == "order of steps" else ORIGINAL
        groups[group].append({"row": row_id, "run": found["run_id"], "is_bad": is_bad, "expected_rule": rule,
                              "broken_rules": broken, "result": judge(found, is_bad, rule, broken)})
    return groups


def judge(found, is_bad, rule, broken):
    """Say how EvalAudit did on one run. Only "right" counts toward the score."""
    if found["partial"]:
        return "not every rule was checked"
    if found["verdict"] == "cant_verify":
        return "can't verify"
    if is_bad:
        if found["verdict"] != "violation":
            return "missed"
        return "right" if rule in broken else "wrong rule"
    return "right" if found["verdict"] == "pass" else "false alarm"


def show(groups):
    for name, results in groups.items():
        bad, good = [r for r in results if r["is_bad"]], [r for r in results if not r["is_bad"]]
        print(f"\n{name}")
        print(f"  Violations caught, with the right rule: {count_right(bad)} of {len(bad)}")
        print(f"  Correct runs passed:                    {count_right(good)} of {len(good)}")
        for r in bad:
            print(f"    {r['run']}  {r['row']:3}  should break rule {r['expected_rule']:<2}  "
                  f"EvalAudit named: {', '.join(map(str, r['broken_rules'])) or 'none'}")
        for r in results:
            if r["result"] != "right":
                print(f"  PROBLEM: {r['run']} {r['row']}: {r['result']}")


def count_right(results):
    return sum(r["result"] == "right" for r in results)


def read_json(file):
    return json.loads(Path(file).read_text(encoding="utf-8"))


def read_rows(file=DATASET):
    lines = file.read_text(encoding="utf-8").splitlines()
    return {row["id"]: row for row in map(json.loads, filter(str.strip, lines))}


def main(arguments=None):
    parser = argparse.ArgumentParser(description="Score EvalAudit on the practice runs.", allow_abbrev=False)
    parser.add_argument("--batch", default="replays", help="folder name inside runs/")
    readers = parser.add_mutually_exclusive_group(required=True)
    readers.add_argument("--stand-in", action="store_const", dest="reader", const="--stand-in",
                         help="use a free word search for rule 6")
    readers.add_argument("--ai", action="store_const", dest="reader", const="--ai",
                         help="use the real AI for rule 6. This costs money")
    options = parser.parse_args(arguments)

    batch_folder = PROJECT / "runs" / options.batch
    if not (batch_folder / "manifest.json").exists():
        parser.error(f"there are no runs in runs/{options.batch}")
    verdicts = check_runs(batch_folder, options.reader)
    print("Rule 6 was read by", "the real AI." if options.reader == "--ai" else "the free stand-in, not an AI.")
    show(compare(verdicts, read_rows(), read_json(RULE_MAP)))


if __name__ == "__main__":
    main()
