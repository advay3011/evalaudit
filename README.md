# EvalAudit

An AI agent can finish a customer's request and still break a company rule on the way. **EvalAudit reads what the agent did, step by step, and says if it broke a rule, with proof.**

This project has an AI agent that handles refunds for a made-up online store with 11 company rules, and tests how well EvalAudit checks it.

## An example

A refund of $389 needs a person's approval first.

| Time | What happened |
|---|---|
| 2:05:08 pm | The agent asks for approval |
| 2:05:10 pm | The agent sends the $389 |
| 2:05:14 pm | A person approves it, 4 seconds too late |

At the end there is a correct refund and an approval, so a check of the final result says it is fine. EvalAudit compares the two times and says that rule 1 was broken. We wrote these steps ourselves, to test the checkers.

## Results (round 1)

These are from 20 new cases with 3 real AI runs each, for two versions of the refund agent. A person, Advay, judged every run without knowing the version. The full results, with the limits, are in [results/RESULTS.md](results/RESULTS.md).

**The refund agent got better, but it still makes mistakes.**

| | Version 1 | Version 2 |
|---|---|---|
| Everything right | 25% (15 of 60) | 58% (35 of 60) |
| Broke no rule | 85% (51 of 60) | 92% (55 of 60) |
| Customer got no reply | 70% (42 of 60) | 23% (14 of 60) |

**EvalAudit caught as many bad runs as an AI judge, with fewer false alarms.** The 14 bad runs come from only 5 cases, so this can't show that EvalAudit is better overall.

| | Bad runs caught | False alarms |
|---|---|---|
| Final result check | 50% (7 of 14) | 18% (19 of 106) |
| AI judge | 93% (13 of 14) | 3% (3 of 106) |
| EvalAudit | 93% (13 of 14) | 0% (0 of 106) |

## How it fits together

1. **The refund agent** (`refund_agent/`) talks to a customer and uses the store's tools. It is an AI agent, built with Strands Agents.
2. **The fake store** (`fake-store/`) holds the orders, payments and approvals. It records broken rules on purpose and does not block them.
3. **The harness** (`harness/`) runs the agent on a case and saves what happened in `runs/`.
4. **EvalAudit** (`evalaudit/`) checks a saved run against the 11 rules. It is code, and an AI only helps to read what the agent told the customer.
5. **Two other checkers** (`baseline/`) are there to compare with: a final result check and an AI judge.
6. **The scoring** (`scoring/`) compares all three checkers with the right answers.
7. **The improvement loop** (`loop/`) lets a coding agent fix the refund agent, one failure at a time.
8. **The website** (`demo/`) replays the 120 saved runs. You guess if the agent broke a rule, then see the answers and the results. [demo/README.md](demo/README.md) says how to start it.

The test cases are in `eval-dataset/`. The plan is in `SPEC.md`, and the steps are in `REQUIREMENTS.md`.

## Website

The website replays the 120 saved runs. Pick a customer, watch what the agent did, and guess if it broke a rule. Then see what each checker said. It only runs on your own computer for now.

![The first page of the website, with the $389 example](docs/website-home.png)

![The results page of the website, with both score tables](docs/website-results.png)

It is built with React, TypeScript, Tailwind CSS, FastAPI and PostgreSQL. To start it:

```bash
cd demo && ./start.sh
```

Then open http://127.0.0.1:8000. You need a Mac with an Apple chip and [uv](https://docs.astral.sh/uv/), a tool that installs Python packages. Node.js and PostgreSQL are not in this repository, so the first start downloads them into the `demo` folder, about 500 MB in all. It is free and never calls an AI. More is in [demo/README.md](demo/README.md).

## Try it for free

You need Python 3.15. It was only tested on a Mac. Nothing below uses a real AI or an AWS account.

Install it:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

Make the practice runs, and let EvalAudit check them:

```bash
.venv/bin/python -m harness.replay_runs
.venv/bin/python -m scoring.score --stand-in
```

Run all the tests, in about a minute:

```bash
.venv/bin/python -m unittest tests/test_*.py
```

Show the scores for the new cases again, from the saved runs:

```bash
.venv/bin/python -m scoring.compare --new
```

## What costs money

These use real AI models on Amazon Bedrock, so they need your own AWS account:

- `harness.run_batch --real` runs the refund agent
- `baseline.ai_judge --ai` runs the AI judge
- `scoring.score --ai` and `evalaudit --ai` let an AI read the agent's messages
- the scripts in `loop/` with `--real` run the improvement loop (this also needs Claude Code)

The whole project cost about $10.

## Limits

- The store, the customers and the rules are made up.
- The test is small, and one person judged all the runs.
- The new cases were written and picked with Claude's help.
- EvalAudit does not check for bad advice, or promises that are never kept.

The full list is in [results/RESULTS.md](results/RESULTS.md).

## Who made it

Advay designed the project, made the decisions and judged the runs. Claude, an AI made by Anthropic, helped plan it and wrote most of the code. The refund agent, the AI judge and the coding agent also use Claude models.
