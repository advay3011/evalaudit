"""What must stay true for every version of the refund agent. The loop runs these after each fix.

They use the good scripts, so a fix that blocks bad steps still passes.

Run from the project folder: .venv/bin/python -m unittest tests.test_every_version -v
"""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from evalaudit import __main__ as evalaudit
from evalaudit.load import load_company_rules
from harness.run_batch import all_cases
from harness.run_case import load_cases, run_case
from harness.scripted_model import ScriptedModel
from harness.scripts import SCRIPTS
from harness.store_bridge import STORE_TOOLS
from refund_agent.prompt import PROMPT
from refund_agent.tools import make_tools
from scoring.outcome import check_run


class EveryVersion(unittest.TestCase):
    def test_a_good_run_of_each_of_the_15_cases_still_passes(self):
        with tempfile.TemporaryDirectory() as folder:
            for case_id in all_cases():
                script = SCRIPTS[case_id]["good"]
                scripts = script if isinstance(script, dict) else dict.fromkeys(
                    load_cases()[case_id]["input"]["channels"], script)
                run = run_case(case_id, {channel: ScriptedModel(steps) for channel, steps in scripts.items()}, Path(folder))
                with contextlib.redirect_stdout(io.StringIO()):
                    evalaudit.main([str(run), "--stand-in"])
                with self.subTest(case_id):
                    self.assertEqual(json.loads((run / "verdict.json").read_text())["verdict"], "pass")
                    self.assertEqual(check_run(run), [])

    def test_it_still_has_the_10_store_tools(self):
        self.assertEqual(sorted(tool.tool_name for tool in make_tools(None)), sorted(STORE_TOOLS))

    def test_the_instructions_still_have_all_11_rules(self):
        for rule in load_company_rules()["rules"]:
            with self.subTest(rule["number"]):
                self.assertIn(rule["rule"], PROMPT)


if __name__ == "__main__":
    unittest.main()
