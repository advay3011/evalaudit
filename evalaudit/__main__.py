"""Check one run and write verdict.json next to it.

    .venv/bin/python -m evalaudit runs/haiku-4-5/run-0001
    .venv/bin/python -m evalaudit runs/replays/run-0001 --replay

Rule 6 needs something to read the agent's messages. Without --ai or --stand-in,
nothing is sent to an AI, and a message that needs reading gives can't verify.
"""

import argparse
import json
from pathlib import Path

from evalaudit.checks import audit
from evalaudit.claim_reader import ai_reader, stand_in_reader
from evalaudit.load import load_company_rules, load_run


def main(arguments=None):
    parser = argparse.ArgumentParser(prog="evalaudit", allow_abbrev=False,
                                     description="Check one run against the company rules.")
    parser.add_argument("run_folder", type=Path)
    parser.add_argument("--replay", action="store_true", help="the run is a replay, so it has no log.jsonl")
    readers = parser.add_mutually_exclusive_group()
    readers.add_argument("--ai", action="store_const", dest="reader", const=ai_reader,
                         help="let the real AI read the agent's messages. This costs money")
    readers.add_argument("--stand-in", action="store_const", dest="reader", const=stand_in_reader,
                         help="use a free word search instead of the AI")
    options = parser.parse_args(arguments)

    if not options.run_folder.is_dir():
        parser.error(f"there is no folder {options.run_folder}")

    result = audit(load_run(options.run_folder, options.replay), load_company_rules(), options.reader)
    verdict_file = options.run_folder / "verdict.json"
    verdict_file.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")

    built = [rule for rule in result["rules"] if rule["verdict"] != "not_built"]
    note = f" (only {len(built)} of {len(result['rules'])} rules checked)" if result["partial"] else ""
    print(f"{result['run_id']}: {result['verdict']}{note}")
    for problem in result["problems"]:
        print(f"  Problem: {problem}")
    for rule in built:
        print(f"  Rule {rule['rule']}: {rule['verdict']}. {rule['reason']}")


if __name__ == "__main__":
    main()
