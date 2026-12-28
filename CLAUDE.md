# EvalAudit project

Read `SPEC.md` before doing anything. It is the plan. If another file disagrees with it, `SPEC.md` wins.

- Work through `REQUIREMENTS.md` one requirement at a time. Show the test output, then stop until Advay says to go on.
- Build S01 end to end first (steps 4 to 7). Stop at every gate in section 10 and wait for Advay.
- The golden dataset's answers are for the scoring script only. Never pass them to the refund agent, EvalAudit or the coding agent.
- Do not change `eval-dataset/`, `fake-store/company_rules.json` or expected answers to make a test pass.
- The fake store records broken rules on purpose. Do not make it block them.
- The AI models run on Amazon Bedrock. Keep AWS credentials out of project files and logs. Say how many model runs a batch needs before starting it.
- Use short, plain words, and name the exact part you mean.
