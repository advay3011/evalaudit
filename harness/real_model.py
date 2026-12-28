"""Connects the refund agent to a real AI on Amazon Bedrock. Using it costs money.

It reads two settings from environment variables:
    MODEL_ID      the exact model ID from the AWS account
    AWS_REGION    the AWS region to use

AWS finds the sign-in details by itself. This project never reads or saves them.
"""

import os

from strands.models import BedrockModel


class MissingSetting(Exception):
    """MODEL_ID or AWS_REGION was not set."""


def real_model():
    """Return the real AI. Nothing is sent to AWS until the agent runs."""
    return BedrockModel(model_id=setting("MODEL_ID"), region_name=setting("AWS_REGION"))


def setting(name):
    """Read one setting. Stop if it is missing, so a wrong model is never used."""
    value = os.environ.get(name, "").strip()
    if not value:
        raise MissingSetting(f"{name} is not set. Set it, then run this again.")
    return value
