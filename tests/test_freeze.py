"""Fails if frozen code changes before requirement 33 is done. It is free.

Run from the project folder: .venv/bin/python -m unittest tests.test_freeze -v
"""

import json
import unittest

from evalaudit import claim_reader
from harness.cost import PRICES
from loop import freeze


class Freeze(unittest.TestCase):
    def test_nothing_frozen_has_changed(self):
        if "### [x] 33." in (freeze.PROJECT / "REQUIREMENTS.md").read_text(encoding="utf-8"):
            self.skipTest("requirement 33 is done, so the freeze is over")
        self.assertEqual(freeze.changed(json.loads(freeze.FREEZE.read_text(encoding="utf-8"))), [])

    def test_the_agent_in_the_folder_is_version_2(self):
        saved = json.loads(freeze.FREEZE.read_text(encoding="utf-8"))["fingerprints"]
        self.assertEqual(saved["refund_agent"], saved["refund_agent at v2"])
        self.assertNotEqual(saved["refund_agent"], saved["refund_agent at v1"])

    def test_one_changed_letter_changes_the_fingerprint(self):
        files = freeze.files_now("evalaudit")
        before = freeze.fingerprint(files)
        files["evalaudit/checks.py"] += b" "
        self.assertNotEqual(freeze.fingerprint(files), before)

    def test_the_frozen_models_have_a_price_and_rule_6_uses_its_own(self):
        self.assertTrue(set(freeze.MODELS.values()) <= set(PRICES))
        self.assertIn(claim_reader.MODEL_ID, freeze.MODELS.values())


if __name__ == "__main__":
    unittest.main()
