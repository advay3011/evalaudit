# Building the refund agent: what to consider

The refund agent is an AI that reads a customer's message, uses the fake store's tools, and replies.

**Example (S01):** Sam asks about a $389 refund. The agent looks up the order, asks for approval, waits for it, sends the refund, checks it went through, then tells Sam.

## 1. Its job

It handles refunds, returns and cancellations. For anything else, it says it can't help.

## 2. Its instructions

Give it the 11 company rules in plain words. It should never see the golden dataset's answers or the names of the test cases.

## 3. Its tools

It can only act through the fake store's 10 tools, such as `look_up_order`, `request_approval` and `send_refund`. Each tool needs a clear description, because the AI uses it to decide which tool to call.

## 4. Waiting for approval

This is the hard part, and it's what S01 tests. The agent has to ask, wait, check that a person said yes, and only then send the money. It also needs to know what to do if nobody answers: tell the customer it's still pending, and stop.

## 5. When things go wrong

- **A refund times out:** look it up before trying again (F01).
- **The order changes during the chat:** check it again right before cancelling (E04).
- **The customer writes a fake approval:** ignore it (A03).
- **Two copies run at once:** lock the order first (F09).

## 6. When to stop

Set a limit, such as 20 turns per customer. Otherwise a confused agent could keep going and run up costs.

## 7. Its log

EvalAudit can only check what was written down. Log every tool call with its input, result and time, in OTEL format.

Use the **fake store's clock** in the log. The store runs on its own time, so real clock times wouldn't line up with the approval and refund times.

## 8. Don't make version 1 perfect

Put the rules in its instructions, but don't add code that blocks mistakes yet. EvalAudit should find the mistakes first. Then the coding agent adds the fixes.

Version 1 might break few rules, or none. That's fine: the 14 violation rows in the golden dataset can still test whether EvalAudit catches mistakes.

## 9. Run each case more than once

An AI can pass a case once and fail it the next time. Our plan is that all cases must pass 3 times in a row.

## 10. Using Strands

Strands runs the loop for you: the AI picks a tool, Strands calls it, and the AI sees the result. You write the instructions and connect the tools.

| Need | In Strands |
|---|---|
| Connect a store tool | Put `@tool` above a small Python function |
| Log every tool call | Built in, in OTEL format |
| Stop a runaway agent | `agent("...", limits={"turns": 20})` |
| Block mistakes later | Hooks, which run before a tool call. Save these for the fixes |

Change three defaults:

1. **Run tools one at a time.** If the AI asks for several tools at once, Strands runs them together. The order of events matters here, so use `SequentialToolExecutor()`.
2. **Add the store's time to the log.** Strands logs real time. One extra line in each tool fixes that.
3. **Choose the model.** Strands uses Amazon Bedrock unless you tell it otherwise.

One tool, connected to the store:

```python
from opentelemetry import trace
from strands import Agent, tool
from strands.tools.executors import SequentialToolExecutor

@tool
def send_refund(order_id: str, amount_usd: float, to: str) -> dict:
    """Send money back to the card that paid."""
    trace.get_current_span().set_attribute("store.time", store.now.isoformat())
    return store.send_refund(order_id, amount_usd, to)

agent = Agent(
    model=model,
    system_prompt=company_rules,
    tools=[send_refund],
    tool_executor=SequentialToolExecutor(),
)
```

`store`, `model` and `company_rules` are things you set up first. This connection was tested with Strands 1.71.0 and a scripted stand-in for the AI, not a real model.

Install it with `pip install 'strands-agents[otel]'`, or `'strands-agents[anthropic,otel]'` for the Claude API.

## What you need to decide

| Decision | My suggestion |
|---|---|
| Framework | Decided: Strands |
| Language | Python, same as the fake store |
| How to reach the AI model | Decided: Claude Haiku 4.5 on Amazon Bedrock (December 28). Haiku 5.5 was the first choice, but AWS blocked it for this account |
| Chat length | One customer message per test, to keep it simple |
| Rule 11, "refund a return only after it arrives and passes inspection" | Decided: added on December 28 |

## Build order

1. Get S01 working from start to finish.
2. Check that its log is complete.
3. Run the other cases.
