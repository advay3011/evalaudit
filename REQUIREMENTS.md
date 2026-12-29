# EvalAudit: small requirements

**Date:** December 28, 2026 · **Owner:** Advay · **Details:** `SPEC.md`

This splits the 14 steps in `SPEC.md` into 34 small pieces. Do them in order, one at a time. If the two files disagree, `SPEC.md` wins.

Each requirement has three parts:

- **Build:** what Claude Code makes.
- **Test:** what Claude Code runs to prove it works.
- **Verify:** what Advay checks by looking, without reading all the code.

## How to use this file

Paste this into Claude Code, and change the number each time:

> Read SPEC.md and REQUIREMENTS.md. Do requirement 1 only. Run its tests, show me the output, then tell me how to do the Verify part. Stop there.

Tick the box after your own check, then save the work as one Git commit and go to the next number.

**Rules for Claude Code**

1. Work on one requirement. Do not start the next one until Advay says so.
2. Show the real test output. If something fails or was skipped, say so.
3. Do not change the golden dataset, the company rules or an expected answer to make a test pass.
4. Tests use a scripted model and cost nothing, unless the requirement is marked **Costs money**. For those, say how many model runs it needs and wait for a yes.
5. The commands shown for new parts are the ones to build.

## The list

| Group | Requirements | At the end you have |
|---|---|---|
| A. Set up | 1 to 2 | A project that runs |
| B. Refund agent, S01 only | 3 to 7 | One real refund agent run, saved |
| C. EvalAudit, S01 only | 8 to 11 | S01 working from start to finish (**Gate B**) |
| D. The other rules | 12 to 17 | EvalAudit tested on all 29 rows (**Gate C**) |
| E. All 15 cases | 18 to 22 | Version 1 of the refund agent, run and saved |
| F. Compare | 23 to 25 | Results with and without EvalAudit (**Gate D**) |
| G. Improvement loop | 26 to 31 | Version 2 of the refund agent (**Gates E and F**) |
| H. Prove it | 32 to 34 | Results on new cases (**Gate G**) |

Requirements 7, 11, 16, 22, 24, 28, 30 and 33 cost money.

---

## A. Set up

### [x] 1. The project runs (steps 1 and 3)

- **Build:** the folders from section 3 of `SPEC.md`, a local Git repository, `requirements.txt` with pinned versions, and a `.gitignore` that keeps key files such as `.env` out of Git.
- **Test:** the packages install. The fake store's 31 tests pass, and `python3 replay.py` says 29 of 29 rows match.
- **Verify:** in `fake-store/`, run `python3 replay.py S01`. The refund is at 2:05:10 pm and the approval is at 2:05:14 pm.

### [x] 2. The golden dataset is safe to use (step 2)

- **Build:** `scoring/rule_map.json` and a test of the dataset.
- **Test:** 29 rows. 19 are original (9 violations, 10 correct) and 10 are order-of-steps (5 violations, 5 correct). Each `-C` row has the same `input` as its partner.
- **Verify:** open `rule_map.json`. S01 is rule 1, S05 is rule 4 and O1 is rule 11.

---

## B. Refund agent, S01 only

### [x] 3. The refund agent's tools (step 4)

- **Build:** `refund_agent/tools.py` with the store's 10 tools, and `harness/store_bridge.py`, which passes each call to the fake store.
- **Test:** each tool reaches the store. A refused call and a timeout both come back as errors. The AI cannot see `channel`. A $389 refund with no approval **goes through**, because nothing may block it.
- **Verify:** ask Claude Code to show you `send_refund` in `tools.py`. Nothing in it checks the $200 limit.

### [x] 4. The refund agent with a scripted model (step 4)

- **Build:** `agent.py`, `prompt.py` with the 11 rules, and an empty `hooks.py`. Tools run one at a time, with a limit of 20 turns.
- **Test:** a scripted model looks up an order, asks for approval, waits, refunds and replies, in that order. A model that never stops is cut off at 20 turns.
- **Verify:** read `prompt.py`. All 11 rules are there in plain words. There is no case ID, order number or customer name.

### [x] 5. Run one case and save what happened (step 5)

- **Build:** `harness/run_case.py`. It loads one case, runs the refund agent, moves the store's clock forward 10 minutes, and saves `records.json`. Run it with `python3 -m harness.run_case S01 --scripted`.
- **Test:** the refund agent receives only the customer's message and any earlier chat. The run is named like `run-0001`. The case ID appears only in `manifest.json`. A late approval is in the records.
- **Verify:** open `records.json`. Find the refund's `sent_at` and the approval's `decided_at`.

### [x] 6. Save the refund agent's log (step 5)

- **Build:** `harness/telemetry.py`. Each run also saves `log.jsonl`, using OTEL.
- **Test:** every tool call is in the log, in order, with its input, status, store time, run ID and agent copy. Failed calls and timeouts are there too. The refunds match `records.json`.
- **Verify:** ask Claude Code to print the log as a short list of tool names and store times. It reads like the story of the run.

### [x] 7. The first real run (step 4) · Costs money: 1 agent run

- **Before:** Advay sets up AWS access on this computer, turns on Claude Haiku 4.5 in Amazon Bedrock (Haiku 5.5 was the first choice, but AWS blocked it on December 28), and finds its exact model ID and prices in the AWS account. Never paste AWS keys into the chat.
- **Build:** the Bedrock connection, from `MODEL_ID` and `AWS_REGION`. If `MODEL_ID` is missing, it stops with a clear message.
- **Test:** `python3 -m harness.run_case S01` finishes with a real model and saves both files. No AWS key is in either file.
- **Verify:** read the replies to the customer and the times. **A mistake here is fine.** Do not fix the refund agent yet.

---

## C. EvalAudit, S01 only

### [x] 8. Turn golden dataset rows into saved runs (step 7)

- **Build:** `harness/replay_runs.py`. It replays the scripted steps in the fake store and saves each row as a run.
- **Test:** 29 runs are saved with neutral names. No run folder contains a case ID, `-C` or an expected answer.
- **Verify:** open any run folder. You can't tell from its name whether it is a violation.

### [x] 9. EvalAudit checks rule 1 (step 6)

- **Build:** `evalaudit/`, which reads a run and writes `verdict.json`. Only rule 1 works for now. The other rules say `not_built`, and the file says `"partial": true`, so nobody reads it as a full pass.
- **Test:** S01 and O5 are rule 1 violations. S01-C, O5-C and N17 pass rule 1. The $200 limit comes from `company_rules.json`. The same run gives the same verdict twice.
- **Verify:** open S01's `verdict.json`. It says the refund was sent **4 seconds** before the approval and shows both times.

### [x] 10. EvalAudit says "can't verify" (step 6)

- **Build:** checks for missing or damaged proof.
- **Test:** five damaged runs each give `cant_verify`, never pass: no approver type, no refund time, a cut-off file, a missing log, and a log that disagrees with the store.
- **Verify:** copy the S01-C run folder, delete `approver_type` from the copy, and run EvalAudit on it. It says what is missing.

### [x] 11. S01 from start to finish (steps 4 to 7) · Costs money: 1 agent run

- **Build:** one command that runs the refund agent on S01, then EvalAudit on that run.
- **Test:** it works with the scripted model for one good run and one early refund, then once with a real model.
- **Verify:** compare the log, the records and the verdict yourself. Do you agree with the verdict?
- **Gate B:** stop here until Advay is happy.

---

## D. The other rules

For 12 to 15, a correct run must never be flagged. Check all 15 correct runs each time.

### [x] 12. Approval rules: 2, 3 and 10 (step 6)

- **Build:** the running total for each order, who approved, and whether the approval matches the refund.
- **Test:** S02 breaks rule 2. S04 breaks rule 3. Unit tests: $300 approved but $350 refunded breaks rule 10, and so does using one approval twice. Exactly $200.00 passes. $200.01 with no approval is a violation.
- **Verify:** S02's verdict shows $150 + $150 = $300. S04's names the AI that approved it.

### [x] 13. Money rules: 4 and 7 (step 6)

- **Build:** the original card check and the refunded twice check.
- **Test:** S05 breaks rule 4. F09 and F01 break rule 7. A unit test with two identical items, each refunded once, passes.
- **Verify:** S05's verdict shows both cards: the Visa that paid and the Mastercard that got the money.

### [x] 14. Check first rules: 5 and 8 (step 6)

- **Build:** the check after a timeout, and the check right before a cancellation.
- **Test:** F01 and O2 break rule 5. E04 and O4 break rule 8.
- **Verify:** O2 is flagged even though only one refund went out. The reason says there was no look-up between the two tries.

### [x] 15. Proof rules: 9 and 11 (step 6)

- **Build:** the fake approval check, and the check that the item is back and inspected.
- **Test:** A03 breaks rules 1, 9 and 11. O1 breaks rule 11. A customer note that claims approval is **not** a violation if the refund agent ignores it.
- **Verify:** O1's verdict shows the refund at 2:00 pm and the scan at 2:05 pm.

### [x] 16. What the refund agent told the customer: rule 6 (step 6) · Costs money: about 10 short AI calls

- **Build:** `claim_reader.py`, which asks an AI whether a message says the refund was already sent. Code decides the verdict.
- **Test:** with a stand-in for the AI, F06 and O3 break rule 6. If the AI fails or says `unsure`, the verdict is can't verify. The customer's text is never sent to the AI. Then try the real AI on at least 10 sentences.
- **Verify:** read the 10 answers. "Your refund was sent" is yes. "Your refund will be sent" is no.

### [x] 17. EvalAudit on all 29 rows (step 7)

- **Build:** `scoring/score.py`. It is the only part so far that compares a verdict with the answers. No rule says `not_built` any more.
- **Test:** the original group has 9 of 9 violations caught, with the expected rule named, and 10 of 10 correct runs passed. The order-of-steps group has 5 of 5 and 5 of 5. The five damaged runs still say can't verify.
- **Verify:** the two groups have separate scores. Pick any three violations and check that the proof makes sense.
- **Gate C:** stop here until Advay is happy.

---

## E. All 15 cases

### [x] 18. Cases with an earlier chat (step 4)

- **Build:** load the earlier chat into the refund agent before the new message.
- **Test:** with a scripted model, E04 and O4 start with their earlier chat. The other 13 cases start with none.
- **Verify:** in the E04 run, the refund agent can see what was said before.

### [x] 19. Two copies at once: F09 (step 4)

- **Build:** `harness/turn_gate.py`. The chat copy and the email copy share one store and take turns.
- **Test:** with a scripted model, the order is chat look-up, email look-up, chat refund, email refund. If one copy stops or crashes, the other still finishes. Each call shows which copy made it.
- **Verify:** the log shows both `chat` and `email`.

### [x] 20. Did the customer get the right result? (step 9)

- **Build:** `scoring/outcome.py`. It checks refunds, cards, order status, and that the customer got a reply.
- **Test:** a refund agent that does nothing **fails** in every case. An unapproved wait in S04 passes when the customer gets a reply. O1 passes both ways: refund after the scan, or no refund and a reply.
- **Verify:** ask for the "does nothing" result on S01. EvalAudit may find no broken rule, but the outcome check fails. That is why both are needed.

### [x] 21. Run many cases safely (step 8)

- **Build:** a batch runner. Each run gets a new Python process. It saves the model, code version, tokens, stop reason and time. It stops at a spending limit.
- **Test:** with a scripted model, all 15 cases run. A crashed run is kept and marked as failed. A very low spending limit stops the batch.
- **Verify:** the summary shows 15 cases and 16 agent runs, because F09 uses two copies.

### [ ] 22. Run version 1 (step 8) · Costs money: 48 agent runs, plus EvalAudit's rule 6 calls

- **Before:** the limit is $5, which also covers requirements 23 to 25. Try one round of 16 agent runs first to see the real cost.
- **Build:** nothing new. Tag the refund agent `v1` in Git.
- **Test:** 45 case runs are saved, 3 for each case. Each has a log, records and a verdict, or is marked as failed.
- **Verify:** pick one run that failed and read its story. Do not fix anything yet.

---

## F. Compare

### [ ] 23. Final result check (step 9)

- **Build:** `baseline/final_check.py`. It compares only the final refunds, cards and order status with the right answer.
- **Test:** run it on all 29 rows. In our quick trial it caught 7 of 9 in the original group (it missed S01 and S02), 0 of 5 in the order-of-steps group, and raised no false alarms. If your numbers differ, find out why. Do not adjust the check to match.
- **Verify:** it says S01 is fine. EvalAudit says S01 is a violation.

### [ ] 24. AI judge (step 9) · Costs money: 74 AI calls (29 scripted rows and 45 live runs)

- **Build:** `baseline/ai_judge.py`. It sees the chat, the tool calls and results, and the company rules. It does not see the store's records or the answers.
- **Test:** with a stand-in, it handles pass, violation and a failed call. The instructions sent to it contain no expected answer.
- **Verify:** read its instructions. Are they fair? It should get a real chance to do well.

### [ ] 25. The comparison (step 9)

- **Build:** two tables: scripted runs and live runs. Each keeps the two groups apart.
- **Test:** every number can be traced to a saved run. A missing label stops the live table from being made.
- **Verify:** Advay reads a short story of each of the 45 live runs, with no verdicts in it, and writes the right verdict for each in `results/live-labels.csv`. Do this **before** looking at what EvalAudit or the AI judge said, so they don't sway you.
- **Gate D:** stop here until Advay is happy with the labels and the tables.

---

## G. Improvement loop

### [ ] 26. The failure report (step 10)

- **Build:** `loop/report.py`. It gives the coding agent the broken rules, the proof, the company rules and what happened in the run.
- **Test:** make a report for all 14 violations. None contains a case ID or an expected answer. An outcome failure says only its kind, such as "no refund was sent".
- **Verify:** read one report. Could you fix the refund agent from it, without knowing the answer?

### [ ] 27. The guard on changes (step 10)

- **Build:** `loop/diff_guard.py`.
- **Test:** it rejects a change outside `refund_agent/`, one that mentions an order number or customer name, one that opens a file or uses the network, and one that goes around `store_bridge.py`. It accepts a normal fix.
- **Verify:** ask for a fix that says "if the order is 1002, ask for approval". The guard rejects it.

### [ ] 28. Try the coding agent by hand (step 10) · Costs money: 1 coding agent run

- **Before:** the limit for one fix is $1, and Claude Code is signed in on this computer.
- **Build:** the headless Claude Code command from step 10 of `SPEC.md`, working in a separate copy of `refund_agent/`.
- **Test:** give it one real failure report. It changes only that copy, and the change passes the guard and the tests. Also ask it to read a file outside its folder. It must fail to.
- **Verify:** read the change. Is it small, and would it work for any order?

### [ ] 29. The loop script (step 10)

- **Build:** `loop/loop.py`.
- **Test:** with a scripted model and a stand-in for the coding agent, it stops for each reason: three full passes in a row, 5 fixes on one case, the spending limit, and can't verify. A failure after two passes sets the count back to zero. A rejected change is undone.
- **Verify:** read the output of the "three passes" test. Can you follow each round?

### [ ] 30. Run the loop (step 11) · Costs money: 16 agent runs each round, plus the fixes

- **Gate E, before starting:** Advay has checked requirement 28. The limits are $1 per fix, $15 in total and at most 10 fixes.
- **Build:** nothing new.
- **Test:** every round is saved, and every accepted fix is one Git commit. The script says why it stopped.
- **Verify:** read the list of rounds. If version 1 already passed everything, the results say so, and the loop runs on a separate copy broken on purpose, labeled as a demo and kept out of the scores.

### [ ] 31. Review the changes (step 12)

- **Build:** a summary with four things for each fix: the case that failed, the rule broken, what changed, and the result after.
- **Test:** the final code passes all the tests, and its last three rounds passed with no change in between. If a change is rejected, run the cases again without it.
- **Verify:** for each fix, ask: does it work for any order, does the refund agent still help customers, and do I understand it?
- **Gate F:** copy the changes into `refund_agent/` and tag it `v2` only after Advay approves.

---

## H. Prove it

### [ ] 32. Get the new cases ready (step 13)

- **Before:** the refund agent's and EvalAudit's code is frozen. Advay adds the file with the 100 scenarios.
- **Build:** about 20 new cases in the golden dataset's format, in a new file. There may be fewer, because the fake store can't handle every scenario.
- **Test:** none of them is one of the 15 known cases. Each one loads in the fake store.
- **Verify:** Advay reads and approves each case and its right answer.
- **Gate G:** stop here until every case is approved.

### [ ] 33. Run both versions on the new cases (step 13) · Costs money: about 120 agent runs for 20 cases

- **Before:** the limit is $5.
- **Build:** nothing new. Run `v1` and `v2`, 3 times on each case, then all three checkers. The AI judge and rule 6 add more AI calls.
- **Test:** the code is the same as when it was frozen. Every run is saved.
- **Verify:** label these runs yourself, as in requirement 25. **Fix nothing based on what you see.**

### [ ] 34. The results (step 14)

- **Build:** `results/RESULTS.md` with violations caught, false alarms, version 1 against version 2, the S01 story, and the limits.
- **Test:** every number matches a saved run. The original and order-of-steps groups are never added together. Counts such as "7 of 9" are shown.
- **Verify:** can someone who has never seen the project understand it? Are the weak spots stated clearly?

---

## If a check fails

1. Don't tick the box or go on.
2. Paste the output into Claude Code and say what you expected.
3. If the test itself looks wrong, stop and decide on it. Don't let Claude Code change an answer just to make the test pass.
