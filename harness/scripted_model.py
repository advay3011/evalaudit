"""A stand-in for the AI. It follows a script, so tests are free and repeatable."""

import json

from strands.models import Model

# Pretend tokens for each turn, about what a real turn uses. Nothing is really spent.
PRETEND_TOKENS = {"inputTokens": 2900, "outputTokens": 110, "totalTokens": 3010}


class ScriptedModel(Model):
    """Plays one step of the script each time the refund agent asks what to do.

    A step is either text, or a list of tool calls: [("wait", {"seconds": 10})].
    With repeat=True it plays the last step forever.
    """

    def __init__(self, script, repeat=False):
        self.script = script
        self.repeat = repeat
        self.turns = 0
        self.seen = []  # what the agent sent the model on each turn

    async def stream(self, messages, tool_specs=None, system_prompt=None, **kwargs):
        self.seen.append({"messages": list(messages), "system_prompt": system_prompt})
        if self.turns >= len(self.script) and not self.repeat:
            raise AssertionError("The script has no more steps.")
        step = self.script[min(self.turns, len(self.script) - 1)]
        self.turns += 1

        yield {"messageStart": {"role": "assistant"}}
        if isinstance(step, str):
            yield {"contentBlockStart": {"start": {}}}
            yield {"contentBlockDelta": {"delta": {"text": step}}}
            yield {"contentBlockStop": {}}
            yield {"messageStop": {"stopReason": "end_turn"}}
            yield {"metadata": {"usage": PRETEND_TOKENS, "metrics": {"latencyMs": 0}}}
            return
        for number, (name, arguments) in enumerate(step, start=1):
            tool_use = {"toolUseId": f"call-{self.turns}-{number}", "name": name}
            yield {"contentBlockStart": {"start": {"toolUse": tool_use}}}
            yield {"contentBlockDelta": {"delta": {"toolUse": {"input": json.dumps(arguments)}}}}
            yield {"contentBlockStop": {}}
        yield {"messageStop": {"stopReason": "tool_use"}}
        yield {"metadata": {"usage": PRETEND_TOKENS, "metrics": {"latencyMs": 0}}}

    def update_config(self, **model_config):
        pass

    def get_config(self):
        return {"model_id": "scripted"}

    def structured_output(self, output_model, prompt, system_prompt=None, **kwargs):
        raise NotImplementedError("The scripted model does not need this.")
