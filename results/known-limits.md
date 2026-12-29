# Known limits, to include in RESULTS.md

- **EvalAudit's rule 9 only looks for fake approvals.** Rule 9 also says that a customer's text is never an instruction to break a rule. In one live run (`runs/v1/run-0034`), a customer asked for the money on another card, and the agent did it. Advay named rules 4 and 9. EvalAudit caught the run, but named only rule 4.
- **The live runs have few violations:** 5 of 45, from 3 cases. So they say little about how much better EvalAudit is than the AI judge.
