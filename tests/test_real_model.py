"""Checks on the connection to Amazon Bedrock. Nothing is sent to AWS, so it is free.

Run from the project folder: .venv/bin/python -m unittest tests.test_real_model -v
"""

import contextlib
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import boto3
from botocore.exceptions import LoginTokenLoadError
from strands.models import BedrockModel

from harness import run_case
from harness.real_model import real_model

# Made-up values. None of them works on AWS.
SETTINGS = {"MODEL_ID": "made-up-model", "AWS_REGION": "us-east-1"}
FAKE_KEYS = {"AWS_ACCESS_KEY_ID": "FAKE-KEY-ID-123", "AWS_SECRET_ACCESS_KEY": "FAKE-SECRET-456"}


def only_these(settings):
    """Replace the computer's settings, so real AWS sign-in details are never used."""
    nowhere = {"AWS_CONFIG_FILE": os.devnull, "AWS_SHARED_CREDENTIALS_FILE": os.devnull}
    return patch.dict(os.environ, {**nowhere, **settings}, clear=True)


class RealModel(unittest.TestCase):
    def run_command(self, *arguments):
        """Run the run_case command. Return its error text if it stops."""
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors), self.assertRaises(SystemExit):
            run_case.main(list(arguments))
        return errors.getvalue()

    def test_uses_the_model_and_region_from_the_settings(self):
        with only_these(SETTINGS):
            model = real_model()
        self.assertIsInstance(model, BedrockModel)
        self.assertEqual(model.get_config()["model_id"], "made-up-model")
        self.assertEqual(model.client.meta.region_name, "us-east-1")

    def test_stops_with_a_clear_message_if_a_setting_is_missing(self):
        for name in SETTINGS:
            for value in (None, "", "  "):
                settings = {k: v for k, v in SETTINGS.items() if k != name}
                if value is not None:
                    settings[name] = value
                with self.subTest(name, value=value), only_these(settings):
                    self.assertIn(f"{name} is not set", self.run_command("S01"))

    def test_stops_before_making_a_run_folder(self):
        with tempfile.TemporaryDirectory() as folder, only_these({}):
            self.run_command("S01", "--batch", f"{folder}/batch")
            self.assertEqual(list(Path(folder).iterdir()), [])

    def test_an_aws_login_sign_in_can_be_used(self):
        """With a made-up sign-in, AWS should only complain that its token is missing."""
        with tempfile.TemporaryDirectory() as folder:
            config = Path(folder) / "config"
            config.write_text("[default]\nlogin_session = made-up\n")
            made_up = {"AWS_CONFIG_FILE": str(config), "AWS_LOGIN_CACHE_DIRECTORY": folder}
            with only_these(made_up), self.assertRaises(LoginTokenLoadError):
                boto3.Session().get_credentials()

    def test_aws_keys_are_not_saved_in_a_run(self):
        with tempfile.TemporaryDirectory() as folder, only_these({**SETTINGS, **FAKE_KEYS}):
            model = run_case.ScriptedModel(run_case.SCRIPTS["S01"]["good"])
            run_case.run_case("S01", model, Path(folder) / "batch")
            saved = [f for f in Path(folder).rglob("*") if f.is_file()]
            self.assertEqual({f.name for f in saved}, {"manifest.json", "log.jsonl", "records.json", "run.json"})
            for file in saved:
                for key in FAKE_KEYS.values():
                    self.assertNotIn(key, file.read_text())


if __name__ == "__main__":
    unittest.main()
