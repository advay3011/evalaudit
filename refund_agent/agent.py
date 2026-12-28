"""Puts the refund agent together: the AI model, its instructions and its tools."""

from strands import Agent
from strands.tools.executors import SequentialToolExecutor

from refund_agent.hooks import HOOKS
from refund_agent.prompt import PROMPT
from refund_agent.tools import make_tools

MAX_TURNS = 20


def make_agent(model, bridge, run_id, channel="chat", earlier_chat=None):
    """Build one copy of the refund agent."""
    return Agent(
        model=model,
        system_prompt=PROMPT,
        tools=make_tools(bridge),
        tool_executor=SequentialToolExecutor(),
        hooks=HOOKS,
        messages=earlier_chat,
        trace_attributes={"run.id": run_id, "agent.copy": channel},
        callback_handler=None,
    )


def answer(agent, customer_message):
    """Let the refund agent work on one customer message until it stops."""
    return agent(customer_message, limits={"turns": MAX_TURNS})
