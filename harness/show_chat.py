"""Print the chat the refund agent could see when it started, from the run's log.

    .venv/bin/python -m harness.show_chat runs/trial/run-0001
"""

import json
import sys
from pathlib import Path

NAMES = {"user": "Customer", "assistant": "Agent"}


def chat_at_the_start(run_folder):
    """Return (who, text) for each message in the AI's first turn."""
    lines = (Path(run_folder) / "log.jsonl").read_text(encoding="utf-8").splitlines()
    first_turn = next(step for step in map(json.loads, lines)
                      if step["attributes"]["gen_ai.operation.name"] == "chat")
    for event in first_turn["events"]:
        if "gen_ai.input.messages" in event["attributes"]:
            messages = json.loads(event["attributes"]["gen_ai.input.messages"])
            return [(NAMES[m["role"]], part["content"]) for m in messages for part in m["parts"]]
    raise ValueError("The log doesn't show what the AI was given.")


def main():
    print("What the agent could see when it started:")
    for who, text in chat_at_the_start(sys.argv[1]):
        print(f"  {who}: {text}")


if __name__ == "__main__":
    main()
