"""Checks on the guard. Changes are made to a copy of the refund agent, so nothing real is touched.

Run from the project folder: .venv/bin/python -m unittest tests.test_diff_guard -v
"""

import tempfile
import unittest
from pathlib import Path

from loop.diff_guard import check_change
from tests.guard_examples import BAD, CANCEL, GOOD, SEND, add_before, make_copy

HOOK = '''"""Checks that run after a tool call."""

from strands.hooks import AfterToolCallEvent, HookProvider


class CountCalls(HookProvider):
    def __init__(self):
        self._count = 0

    def register_hooks(self, registry, **kwargs):
        registry.add_callback(AfterToolCallEvent, self.count)

    def count(self, event):
        self._count += 1


HOOKS = [CountCalls()]
'''


class DiffGuard(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.before, self.after = make_copy(Path(folder.name) / "a"), make_copy(Path(folder.name) / "b")
        self.agent = self.after / "refund_agent"

    def problems_with(self, code):
        """Put this code in hooks.py and ask the guard."""
        (self.agent / "hooks.py").write_text(code, encoding="utf-8")
        return check_change(self.before, self.after)

    def assert_rejected(self, codes, reason):
        for code in codes:
            with self.subTest(code):
                self.assertIn(reason, " ".join(self.problems_with(code)))

    def test_it_accepts_a_normal_fix(self):
        add_before(self.after, CANCEL, GOOD)
        self.assertEqual(check_change(self.before, self.after), [])

    def test_it_accepts_a_new_hook_and_new_instructions(self):
        prompt = self.agent / "prompt.py"
        prompt.write_text(prompt.read_text().replace("HOW TO WORK", "HOW TO WORK\n\n- Check twice."))
        self.assertEqual(self.problems_with(HOOK), [])

    def test_it_rejects_if_the_order_is_1002_ask_for_approval(self):
        add_before(self.after, SEND, BAD)
        self.assertIn("it mentions 1002, from the test cases.", " ".join(check_change(self.before, self.after)))

    def test_it_rejects_names_emails_cards_and_case_ids(self):
        self.assert_rejected(['WHO = "Maya Torres"', 'who = "maya"', "maya_first = True", "# only for Maya",
                              'TO = "maya.torres@example.com"', 'CARD = "visa-7730"', 'CASE = "S02"',
                              'BOSS = "Dana Ruiz"'], "from the test cases")

    def test_it_rejects_an_order_number_split_up_to_hide_it(self):
        self.assert_rejected(['X = "10" + "02"', "X = 1000 + 2", "X = 1_002", 'X = "1" + "0" + "02"', "X = 501 * 2"],
                             "it mentions 1002")

    def test_it_rejects_a_change_outside_the_agents_folder(self):
        (self.after / "evalaudit").mkdir()
        (self.after / "evalaudit" / "checks.py").write_text("PASS = True\n")
        self.assertEqual(check_change(self.before, self.after),
                         ["evalaudit/checks.py: this file is outside refund_agent/."])

    def test_it_rejects_opening_files_the_network_and_other_programs(self):
        self.assert_rejected([
            'open("x")', "import os", "import socket", "import urllib.request", "import subprocess", "import boto3",
            "from pathlib import Path", "import dataclasses\ndataclasses.sys.modules", "eval('1')",
            "from dataclasses import sys", "from strands.tools.mcp import MCPClient", "from strands import models",
            "import strands", "__import__('os')", "from json import *"], "not allowed")

    def test_it_rejects_going_around_the_store_bridge(self):
        self.assert_rejected([
            "def f(bridge):\n    return bridge._store", "def f(bridge):\n    x = bridge\n    return x._store",
            "def f(bridge):\n    return bridge.__dict__"], "private part")
        self.assert_rejected(["def f(bridge):\n    bridge.call = None", "def f(bridge):\n    return bridge.store"],
                             "goes around the store bridge")
        self.assert_rejected(["from harness.store_bridge import StoreBridge", "from store import FakeStore",
                              "def f(bridge):\n    return getattr(bridge, '_sto' + 're')"], "not allowed")

    def test_it_rejects_a_link_and_a_file_that_is_not_python(self):
        (self.agent / "notes.txt").write_text("hello")
        (self.agent / "more.py").symlink_to("/etc/hosts")
        self.assertEqual(check_change(self.before, self.after), [
            "refund_agent/more.py: only ordinary Python files are allowed.",
            "refund_agent/notes.txt: only ordinary Python files are allowed."])

    def test_it_rejects_broken_code_and_an_empty_change(self):
        self.assertEqual(check_change(self.before, self.after), ["Nothing was changed."])
        self.assert_rejected(["def f(:"], "not working Python")

    def test_it_never_runs_the_code(self):
        proof = self.after / "it-ran"
        self.problems_with(f"open({str(proof)!r}, 'w')")
        self.assertFalse(proof.exists())


if __name__ == "__main__":
    unittest.main()
