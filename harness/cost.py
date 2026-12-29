"""Works out what a run cost, from the tokens in its log and the price of the AI model."""

import json
from pathlib import Path

HAIKU_4_5 = {"input": 1.10, "output": 5.50}  # dollars for a million tokens, on Amazon Bedrock

PRICES = {
    "us.anthropic.claude-haiku-4-5-20251001-v1:0": HAIKU_4_5,
    # For the AI judge. "us." models cost 10% more than "global." ones.
    "us.anthropic.claude-sonnet-4-6": {"input": 3.30, "output": 16.50},
    "global.anthropic.claude-sonnet-4-6": {"input": 3.00, "output": 15.00},
    "us.anthropic.claude-sonnet-5-6": {"input": 2.20, "output": 11.00},
    "global.anthropic.claude-sonnet-5-6": {"input": 2.00, "output": 10.00},
    "scripted": HAIKU_4_5,  # pretend money, so the spending limit can be tested for free
}


def tokens_used(run_folder):
    """Add up the tokens of every turn in a run's log, for all copies of the agent."""
    total = {"input": 0, "output": 0}
    for line in (Path(run_folder) / "log.jsonl").read_text(encoding="utf-8").splitlines():
        step = json.loads(line)["attributes"]
        if step["gen_ai.operation.name"] == "chat":
            for kind in total:
                total[kind] += step.get(f"gen_ai.usage.{kind}_tokens", 0)
    return total


def cost_usd(model_id, tokens):
    return sum(PRICES[model_id][kind] * count for kind, count in tokens.items()) / 1_000_000
