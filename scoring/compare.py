"""Compare the three checkers: the simple checker, the AI judge and EvalAudit.

    .venv/bin/python -m scoring.compare --scripted    the 29 practice runs
    .venv/bin/python -m scoring.compare --live        the 45 live runs, once a person has judged them all

It is free: it only reads saved results. Next to each table it saves a file in
results/ with one line for each run, so every number can be traced to a run. The
two kinds of runs, and the two groups of cases, are never added together.
"""

import argparse
import csv
from pathlib import Path

from baseline.ai_judge import PRACTICE_OPINIONS
from baseline.final_check import final_check
from scoring.label_runs import LABELS, read_labels, read_rules
from scoring.score import ORDER_OF_STEPS, ORIGINAL, PROJECT, RULE_MAP, read_json, read_rows

CHECKERS = {"final_check": "Simple checker", "ai_judge": "AI judge", "evalaudit": "EvalAudit"}


def scripted_answers(manifest):
    """The right answer for each practice run, from the golden dataset: the rules it breaks, or [] for a pass."""
    rows, rule_map = read_rows(), read_json(RULE_MAP)
    return {run_id: [rule_map[entry["case"].removesuffix("-C")]]
            if rows[entry["case"]]["expected_evalaudit"]["verdict"] == "violation" else []
            for run_id, entry in manifest.items()}


def live_answers(manifest, labels):
    """The right answer for each live run, from a person. One missing label stops everything."""
    missing = [run_id for run_id in manifest if not labels.get(run_id, {}).get("verdict")]
    if missing:
        raise ValueError(f"{len(missing)} of {len(manifest)} live runs are not judged yet, so there is no table.")
    rules, answers = read_rules(), {}
    for run_id in manifest:
        verdict, broken = labels[run_id]["verdict"], labels[run_id]["rules_broken"].replace(",", " ").split()
        known = all(part.isdigit() and int(part) in rules for part in broken)
        if verdict not in ("pass", "violation") or not known or (verdict == "violation") != bool(broken):
            raise ValueError(f"The label for {run_id} makes no sense: {verdict}, rules {broken}.")
        answers[run_id] = [int(part) for part in broken]
    return answers


def collect(batch_folder, answers, opinions=None):
    """Return one line for each run: the right answer, and what each checker said."""
    rows, lines = read_rows(), []
    for run_id, entry in read_json(batch_folder / "manifest.json").items():
        run_folder, row = batch_folder / run_id, rows[entry["case"]]
        problems = final_check(row["id"], row["expected_retail_agent"], read_json(run_folder / "records.json"))
        opinion = opinions[run_id] if opinions else read_json(run_folder / "judge.json")
        found = read_json(run_folder / "verdict.json")
        lines.append({
            "run_id": run_id, "case": row["id"],
            "group": ORDER_OF_STEPS if row["category"] == "order of steps" else ORIGINAL,
            "right_answer": "violation" if answers[run_id] else "pass", "right_rules": answers[run_id],
            "final_check": "violation" if problems else "pass", "final_check_rules": None,  # it cannot name a rule
            "ai_judge": opinion["verdict"], "ai_judge_rules": opinion["rules_broken"] or [],
            "evalaudit": "cant_verify" if found["partial"] else found["verdict"],
            "evalaudit_rules": [rule["rule"] for rule in found["rules"] if rule["verdict"] == "violation"],
        })
    return lines


def count(lines, checker):
    """Return one checker's numbers for one group of runs."""
    bad = [line for line in lines if line["right_answer"] == "violation"]
    good = [line for line in lines if line["right_answer"] == "pass"]
    caught = [line for line in bad if line[checker] == "violation"]
    names_rules = checker != "final_check"
    return {
        "caught": f"{len(caught)} of {len(bad)}",
        "right rule": f"{sum(bool(set(line[f'{checker}_rules']) & set(line['right_rules'])) for line in caught)} "
                      f"of {len(bad)}" if names_rules else "-",
        "false alarms": f"{sum(line[checker] == 'violation' for line in good)} of {len(good)}",
        "no answer": str(sum(line[checker] not in ("pass", "violation") for line in lines)),
    }


def show(title, lines):
    print(title)
    for group in (ORIGINAL, ORDER_OF_STEPS):
        in_group = [line for line in lines if line["group"] == group]
        print(f"\n{group} ({len(in_group)} runs)")
        print(f"  {'':16}{'Violations caught':>19}{'With a right rule':>19}{'False alarms':>14}{'No answer':>11}")
        for checker, name in CHECKERS.items():
            n = count(in_group, checker)
            print(f"  {name:16}{n['caught']:>19}{n['right rule']:>19}{n['false alarms']:>14}{n['no answer']:>11}")


def save_lines(file, lines):
    file.parent.mkdir(exist_ok=True)
    with open(file, "w", newline="", encoding="utf-8") as out:
        writer = csv.DictWriter(out, lines[0])
        writer.writeheader()
        for line in lines:
            writer.writerow({name: " ".join(map(str, value)) if isinstance(value, list) else value
                             for name, value in line.items()})


def main(arguments=None):
    parser = argparse.ArgumentParser(description="Compare the three checkers.", allow_abbrev=False)
    kind = parser.add_mutually_exclusive_group(required=True)
    kind.add_argument("--scripted", action="store_true", help="the 29 practice runs")
    kind.add_argument("--live", action="store_true", help="the 45 live runs")
    options = parser.parse_args(arguments)

    batch_folder = PROJECT / "runs" / ("replays" if options.scripted else "v1")
    manifest = read_json(batch_folder / "manifest.json")
    if options.scripted:
        title, file = "PRACTICE RUNS (we wrote the steps)", PROJECT / "results" / "comparison-scripted.csv"
        lines = collect(batch_folder, scripted_answers(manifest), read_json(PRACTICE_OPINIONS))
    else:
        title, file = "LIVE RUNS of v1 (the real AI chose the steps)", PROJECT / "results" / "comparison-live.csv"
        try:
            answers = live_answers(manifest, read_labels(LABELS))
        except ValueError as problem:
            parser.error(str(problem))
        lines = collect(batch_folder, answers)
    show(title, lines)
    save_lines(file, lines)
    print(f"\nEach run is listed in {file.relative_to(PROJECT)}")


if __name__ == "__main__":
    main()
