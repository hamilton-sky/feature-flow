"""The same task can be started from a terminal or an unattended job."""
import io
import os
import sys
import unittest
from unittest.mock import Mock, patch

from helpers import ROOT

sys.path.insert(0, str(ROOT))
from skywrights.commands import decisions, run
from skywrights.plan import routing


class Modes(unittest.TestCase):
    def test_two_modes_and_legacy_aliases(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertFalse(run.options(["--task", "test"]).ci)
            for flag in ("--ci", "--non-interactive"):
                self.assertTrue(run.options(["--task", "test", flag]).ci)
            os.environ["SKYWRIGHTS_UNATTENDED"] = "1"
            self.assertTrue(run.options(["--task", "test"]).ci)

    def test_ci_never_reads_input_or_approves_mismatched_digest(self):
        with patch.object(sys, "stdin") as stream:
            decisions.approve("ci", "exact", "exact", "plans/f", "small")
            for supplied in (None, "old"):
                with self.assertRaises(decisions.Stop) as pause:
                    decisions.approve("ci", supplied, "exact", "plans/f", "small")
                self.assertEqual(pause.exception.code, 10)
            with self.assertRaisesRegex(decisions.Stop, "Which API"):
                decisions.clarify("ci", "Which API?")
            stream.readline.assert_not_called()

    def test_terminal_explains_approval_and_accepts_explicit_answer(self):
        terminal = io.StringIO("no\nyes\nversion 2\n")
        terminal.isatty = lambda: True
        with patch.object(sys, "stdin", terminal), patch.object(sys, "stderr", Mock()) as output:
            with self.assertRaises(decisions.Stop):
                decisions.approve("interactive", None, "exact", "plans/f", "small")
            decisions.approve("interactive", None, "exact", "plans/f", "small")
            self.assertEqual(decisions.clarify("interactive", "Which API?"), "version 2")
            self.assertIn("commit changes", str(output.write.call_args_list))

    def test_redirected_yes_cannot_approve(self):
        with patch.object(sys, "stdin", io.StringIO("yes\n")):
            with self.assertRaises(decisions.Stop):
                decisions.approve("interactive", None, "exact", "plans/f", "small")

    def test_consultation_preserves_risk_and_rejects_scope_changes(self):
        old = dict(route="careful", risk="high", scope=["auth.py"])
        new = dict(route="quick", risk="low", scope=["auth.py"])
        facts = routing.reconcile(old, new, ROOT)
        self.assertEqual((facts["route"], facts["risk"]), ("careful", "high"))
        with self.assertRaises(ValueError):
            routing.reconcile(old, dict(new, scope=["other.py"]), ROOT)

    def test_resolved_discovery_can_proceed_without_lowering_risk(self):
        previous = dict(route="explore", consult="user", risk="low", scope=["a.py"])
        current = dict(route="quick", risk="low", scope=["a.py"])
        for risk, expected in [("low", "quick"), ("high", "careful")]:
            resolved = routing.reconcile(dict(previous, risk=risk), current, ROOT)
            self.assertEqual(routing.choose("auto", resolved, [], ROOT)[0], expected)

    def test_multiple_consultations_preserve_review_obligations(self):
        initial = dict(route="careful", risk="low", consult="architect", scope=["a.py"])
        unclear = routing.reconcile(initial, dict(route="explore", risk="low", consult="user"), ROOT)
        self.assertEqual(routing.choose("auto", unclear, [], ROOT)[0], "explore")
        resolved = routing.reconcile(unclear, dict(route="quick", risk="low"), ROOT)
        self.assertEqual(routing.choose("auto", resolved, [], ROOT)[:2], ("careful", ["a.py"]))

    def test_user_answers_are_restored_only_for_the_same_context(self):
        from helpers import Repo
        from skywrights.commands.run_agents import Agents
        repo = Repo()
        self.addCleanup(repo.close)
        result = dict(feature="example", execution_mode="interactive", consultations=[])
        with patch("skywrights.commands.run_agents.clarify", return_value="version 2"):
            first = Agents(repo.dir, "codex", result, "export")
            first.consult("user", "Which API?")
            self.assertEqual(Agents(repo.dir, "codex", result, "export").answers, first.answers)
            self.assertFalse(Agents(repo.dir, "codex", result, "different task").answers)
            self.assertFalse(Agents(repo.dir, "codex", dict(result, execution_mode="ci"), "export").answers)
