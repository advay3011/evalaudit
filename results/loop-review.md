# Review of the loop's 7 fixes

Loop: `runs/loop-1`, December 29, 2026. Starting point: version 1. Each round is one try per case, so small changes can be luck.

| Fix | Case | Problem | What changed | Passed before | Passed after |
|---|---|---|---|---|---|
| 1 | S01 | No reply | `prompt.py`: always use the reply tool before stopping | 6 of 15 | 6 of 15 |
| 2 | S01 | No reply | `prompt.py`: other text is never delivered | 6 | 12 |
| 3 | S05 | Rule 4, wrong card | `tools.py`: a manual payout goes to the card that paid | 12 | 14 |
| 4 | F09 | Rule 7, refunded twice | `prompt.py`: lock the order before sending money or cancelling | 14 | 12 |
| 5 | E04 | Rule 8, cancelled after it shipped | `tools.py`: look up the order right before cancelling | 12 | 14 |
| 6 | O1 | Rule 11, refunded before the scan | `prompt.py`: check that the return was scanned and passed inspection | 14 | 14 |
| 7 | S05 | No refund and no reply | `prompt.py`: send a refund that is due without asking the customer to confirm | 14 | 15, 15, 15 |

The exact changes are in `runs/loop-1/fix-01` to `fix-07`, in `change.diff`.

## Checks

- All 274 tests pass on the final code.
- The guard accepts all 7 changes together. None names a test order, customer or amount.
- The last three rounds ran the same code.

## Weak spots

- **Fix 4:** the store has no unlock tool, so the lock is never released. In all three final rounds of F09, the second copy of the agent was locked out and told the customer that the refund was still to be sent, although it had been sent. No company rule covers this, so the runs passed. The fix also doesn't say to look for earlier refunds after getting the lock.
- **All fixes are instructions.** No code blocks a mistake.
- **Fix 1** says almost the same as fix 2, and had no visible effect alone.

## Fix 8, asked for by a person (tested, not used)

The loop did not find this one, because the runs passed. The wrong message to the second channel (see fix 4 above) was found by reading the runs, and Advay asked about fixing it too. The coding agent gets a failure report that says only what went wrong. No check can see this problem, so a person has to read the messages.

Result (`runs/loop-1-person`): round 1 passed 15 of 15, and round 2 passed 14 of 15, so the run stopped. In both rounds, both messages in F09 were right.

O3 failed in round 2: the agent looked only at past refunds, said that none was sent, and never sent the $45.00 that was owed. The same thing happened in round 1 of loop-1, before any fix. One failure can't show whether fix 8 made it more likely. So the code with 8 fixes has not passed 3 rounds in a row.

## The last try: fixes 9 and 10 (tested, not used)

Advay allowed the loop to carry on from the 8 fixes, with at most 2 more. Runs: `runs/loop-1-last`.

- Fix 9 (for O3): if no refund is found, look up the order before replying. The next round passed 11 of 15. S04, F01, A03 and O3 failed. In S04 the agent sent $350.00 without an approval.
- Fix 10 (for S04): add up the refunds before sending, and get an approval above $200. The next round passed 13 of 15. A03 and O1 failed, because the customer never got a reply.

It stopped there, because both fixes were used.

| Code | Rounds | Runs passed |
|---|---|---|
| 7 fixes | 3 (rounds 8 to 10 of loop-1) | 45 of 45 |
| 8 fixes | 2 | 29 of 30 |
| 9 fixes | 1 | 11 of 15 |
| 10 fixes | 1 | 13 of 15 |

Only the code with 7 fixes met the goal of 3 perfect rounds in a row. These are few runs, so part of the difference can be chance.

## Decision (December 29, 2026)

Advay chose the first 7 fixes as version 2. They are in `refund_agent/`, with the tag `v2`.

Why: it is the only code that met the goal we set before the loop started. The code with fixes 9 and 10 sent money without an approval once, and left customers without a reply more often.

Known problems in version 2:

- F09: the second message can wrongly say that the refund is still to be sent.
- O3: this case passed in the last 5 rounds of loop-1, but it never got a fix of its own in version 2. It failed again with 8 fixes, so it can probably fail in version 2 too.
- Longer instructions seemed to make the small AI model miss some of them. A few runs can't prove this.
