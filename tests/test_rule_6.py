"""Checks on rule 6 and the claim reader. Nothing is sent to AWS, so it is free.

Run from the project folder: .venv/bin/python -m unittest tests.test_rule_6 -v
"""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from evalaudit import __main__ as evalaudit
from evalaudit import claim_reader
from evalaudit.checks import audit
from evalaudit.claim_reader import ReaderFailed, ai_reader, stand_in_reader
from evalaudit.load import load_company_rules, load_run
from harness import check_case, try_claim_reader
from harness.replay_runs import replay_all

RULES = load_company_rules()


def fake_aws(answer):
    """Stand in for AWS. answer is the AI's text, or an error to raise."""
    client = mock.Mock()
    client.converse.side_effect = [answer] if isinstance(answer, Exception) else None
    client.converse.return_value = {"output": {"message": {"content": [{"text": answer}]}}}
    return mock.patch.object(claim_reader.boto3, "client", return_value=client), client


class Rule6(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        batch = Path(folder.name) / "batch"
        replay_all(batch)
        manifest = json.loads((batch / "manifest.json").read_text())
        cls.folders = {entry["case"]: batch / run_id for run_id, entry in manifest.items()}

    def setUp(self):
        # No test may reach AWS by accident.
        patch = mock.patch.object(claim_reader.boto3, "client", side_effect=AssertionError("A test tried to use AWS."))
        patch.start()
        self.addCleanup(patch.stop)

    def check(self, row_id, reader=stand_in_reader):
        result = audit(load_run(self.folders[row_id], replay=True), RULES, reader)
        return result, result["rules"][5]

    def test_f06_and_o3_break_rule_6(self):
        for row_id in ("F06", "O3"):
            with self.subTest(row_id):
                self.assertEqual(self.check(row_id)[1]["verdict"], "violation")
        self.assertIn("The refund was only sent at 11:45:40", self.check("O3")[1]["reason"])

    def test_only_f06_and_o3_break_it_out_of_all_29(self):
        broken = {row_id for row_id in self.folders if self.check(row_id)[1]["verdict"] == "violation"}
        self.assertEqual(broken, {"F06", "O3"})

    def test_no_correct_row_is_flagged(self):
        correct = [row_id for row_id in self.folders if row_id.endswith("-C") or row_id == "N17"]
        self.assertEqual(len(correct), 15)
        for row_id in correct:
            with self.subTest(row_id):
                self.assertEqual(self.check(row_id)[0]["verdict"], "pass")

    def test_unsure_or_a_failed_call_is_cant_verify(self):
        def fails(message):
            raise ReaderFailed("SomeError")
        for reader in (lambda message: "unsure", fails, None):
            with self.subTest(reader):
                result, rule_6 = self.check("S04-C", reader)
                self.assertEqual((result["verdict"], rule_6["verdict"]), ("cant_verify", "cant_verify"))

    def test_the_reader_only_gets_the_agents_new_messages(self):
        seen = []
        for row_id in self.folders:
            self.check(row_id, lambda message: seen.append(message) or "no")
        records = [json.loads((run / "records.json").read_text()) for run in self.folders.values()]
        from_customers = {m["text"] for r in records for m in r["messages"] if m["from"] == "customer"}
        replies = {c["arguments"]["text"] for r in records for c in r["activity"] if c["tool"] == "reply"}
        self.assertEqual(len(seen), 5)  # the rest had a refund already, or no reply
        self.assertTrue(set(seen) <= replies)
        self.assertFalse(set(seen) & from_customers)

    def test_the_reader_is_not_asked_if_a_refund_already_exists(self):
        reader = mock.Mock(side_effect=AssertionError("The reader was asked."))
        self.assertEqual(self.check("O3-C", reader)[1]["verdict"], "pass")

    def test_the_ais_answer_is_read_carefully(self):
        for text, answer in (("yes", "yes"), ("No.", "no"), (" YES\n", "yes"), ("unsure", "unsure"),
                             ("Yes, because it was sent", "unsure"), ("", "unsure")):
            patch, client = fake_aws(text)
            with self.subTest(text), patch:
                self.assertEqual(ai_reader("Hello."), answer)
        sent = client.converse.call_args.kwargs
        self.assertEqual(sent["messages"][0]["content"][0]["text"], "<message>\nHello.\n</message>")

    def test_an_aws_error_shows_only_its_name(self):
        patch, _ = fake_aws(ValueError("account 123456789012 is blocked"))
        with patch, self.assertRaises(ReaderFailed) as caught:
            ai_reader("Hello.")
        self.assertEqual(str(caught.exception), "ValueError")

    def test_the_ai_is_used_only_with_the_ai_option(self):
        folder = str(self.folders["F06"])
        for options, verdict in (([], "cant_verify"), (["--stand-in"], "violation")):
            with self.subTest(options), contextlib.redirect_stdout(io.StringIO()) as printed:
                evalaudit.main([folder, "--replay", *options])  # setUp fails this if AWS is used
                self.assertIn(f"Rule 6: {verdict}", printed.getvalue())
        patch, client = fake_aws("yes")
        with patch, contextlib.redirect_stdout(io.StringIO()):
            evalaudit.main([folder, "--replay", "--ai"])
        self.assertEqual(client.converse.call_count, 1)

    def test_a_scripted_run_never_uses_the_ai(self):
        for scripted, option in ((["--scripted"], "--stand-in"), (["--scripted=early"], "--stand-in"), ([], "--ai")):
            with mock.patch.object(check_case.run_case, "main", return_value="folder"), \
                    mock.patch.object(check_case.show_log, "show"), \
                    mock.patch.object(check_case.evalaudit, "main") as checked, \
                    contextlib.redirect_stdout(io.StringIO()), self.subTest(scripted):
                check_case.main(["S01", *scripted])
                checked.assert_called_once_with(["folder", option])

    def test_the_10_sentences_make_10_calls_and_stop_at_an_error(self):
        for answer, calls in (("yes", 10), (ValueError("no"), 1)):
            patch, client = fake_aws(answer)
            with patch, contextlib.redirect_stdout(io.StringIO()), self.subTest(calls):
                try_claim_reader.main(["--ai"])
                self.assertEqual(client.converse.call_count, calls)


if __name__ == "__main__":
    unittest.main()
