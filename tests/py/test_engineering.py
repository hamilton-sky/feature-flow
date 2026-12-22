"""Engineering judgment stays with agents. These cases exercise what the engine can enforce."""

import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import helpers
from helpers import slow
import test_run_drive
import test_run_entry
from test_drive import FAKE, Fixture, T1

from skywrights.commands import decisions, stop_policy, run_agents
from skywrights.conductor import contract
from skywrights.conductor.errors import Stop
from skywrights.conductor.phases import review
from skywrights.conductor.policy import engineering as policy


def line(action, **extra):
    return "ENGINEERING: " + json.dumps(dict(action=action, summary="Reuse parser", reason="Avoid duplication") | extra)


ASK = line("ask", summary="Change shared API", evidence="Two clients depend on v1",
           alternatives="Keep adapter or migrate both", impact="Breaks v1", recommendation="Retain adapter")
BLOCK = line("block", summary="Missing dependency", evidence="Required upstream release absent")
DEFER = line("defer", kind="debt", summary="Legacy cleanup")
NOTE = line("inform")
DONE = "\nSTATUS: done\nEVIDENCE: passed"
STOP = "\nSTATUS: blocked\nEVIDENCE: see report"


class Reports(unittest.TestCase):
    def test_shared_contract_and_legacy_reply(self):
        for role in policy.PHASE:
            self.assertIn(policy.PROMPT, contract.block(role))
        self.assertEqual(policy.reports("STATUS: done", "builder"), [])
        self.assertEqual(policy.reports("~~~\n" + ASK + "\n~~~" + DONE, "builder"), [])
        self.assertEqual(policy.reports(line("proceed") + DONE, "builder")[0]["action"], "proceed")

    def test_no_authority_or_conflicting_reports(self):
        for text in (ASK + DONE, BLOCK + DONE, ASK + STOP + "\nREVIEW: PASS", ASK + STOP + "\nASK: po",
                     ASK + "\n" + BLOCK + STOP, ASK + STOP + "\nSTATUS: done", NOTE + STOP, line("ask") + STOP,
                     line("defer", kind="debt", blocking=True) + DONE, line("inform", approved=True) + DONE,
                     NOTE.replace("{", '{"action":"ask",') + DONE, line("approve") + DONE,
                     line("inform", summary=" \n") + DONE, "ENGINEERING: {}" + DONE, "ENGINEERING: bad" + DONE):
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, policy.INVALID):
                policy.reports(text, "builder")
        with self.assertRaises(ValueError):
            policy.reports(NOTE + DONE + "\nANSWER: GIVEN", "consultant")

    def test_consultant_default_and_ci_cannot_authorize(self):
        agents = run_agents.Agents.__new__(run_agents.Agents)
        agents.result = {}
        agents.call = Mock(return_value=ASK + STOP)
        agents.consult = Mock(side_effect=AssertionError("consulted"))
        with patch("skywrights.commands.run_agents.git.head", return_value="base"), \
                patch.object(decisions.sys, "stdin", Mock(isatty=Mock(side_effect=AssertionError("stdin")))):
            agents.top = Path(".")
            with self.assertRaises(decisions.Stop) as caught:
                agents.work("feature-planner", "plan", "planner")
            self.assertEqual(caught.exception.code, 10)
            self.assertEqual(decisions.ask(decisions.Mode.CI, "expand?", "risk"), "")
        unattended = stop_policy.Answers.__new__(stop_policy.Answers)
        unattended.mode = decisions.Mode.CI
        unattended.policy = {"SKYWRIGHTS_ON_ASK_USER": "po", "SKYWRIGHTS_ON_REPAIR": "allow"}
        self.assertFalse(unattended.handle(SimpleNamespace(reason="ask-user", text=policy.APPROVAL)))

    def test_reviewer_cannot_defer_an_authorization_at_retry_limit(self):
        for final in (False, True):
            ws = SimpleNamespace(all={}, save=Mock(), get=lambda key: "pair" if key == "review_pass" else "")
            parts = ["1. major - unauthorized change\n" + ASK + STOP, "REVIEW: PASS"]
            with patch.object(review.review_history, "save") as retain, \
                    patch.object(review.stories, "pair", return_value=True), \
                    patch.object(review.paired, "read", return_value=(parts, "no verdict")):
                with self.assertRaisesRegex(Stop, "approval required"):
                    review.record_verdict(ws, "ignored", final)
            retain.assert_called_once_with(ws, "\n".join(parts), final=final)
            with self.assertRaises(Stop):
                policy.record(ws, ["REVIEW: PASS"], "reviewer")
            self.assertEqual(policy.saved(ws.all)[0]["phase"], "review")
            ws.save.assert_called_once()

    def test_malformed_stop_survives_retry(self):
        ws = SimpleNamespace(all={}, save=Mock())
        with self.assertRaises(Stop):
            policy.record(ws, [ASK + DONE], "builder")
        with self.assertRaises(Stop):
            policy.guard(ws.all)

    def test_normal_progress_keeps_authority_but_requirements_and_scope_do_not(self):
        repo = helpers.Repo(local=False)
        self.addCleanup(repo.close)
        plan = repo.path("plans/f")
        ticket = repo.path(T1)
        original = ticket.read_text(encoding="utf-8")
        key = policy.plan_key(plan)
        ticket.write_text(original.replace("open", "resolved") + "Done\n", encoding="utf-8")
        self.assertEqual(policy.plan_key(plan), key)
        for change in ("Touches: ../other", "## Done when\n\n- weaker"):
            ticket.write_text(original.replace("## Done when", change), encoding="utf-8")
            with self.assertRaisesRegex(Stop, "approval"):
                policy.check_plan(SimpleNamespace(plan=plan, all={"approved_inputs": key}))

    def test_optional_and_debt_are_distinct_and_redacted(self):
        text = line("defer", kind="recommendation", reason="token=secret") + "\n" + DEFER + DONE
        rows = policy.reports(text, "builder")
        self.assertEqual([r["kind"] for r in rows], ["recommendation", "debt"])
        self.assertNotIn("secret", str(rows))
        self.assertIsNone(policy.pending(rows))


class Quick(unittest.TestCase):
    setUp = test_run_entry.Entry.setUp
    invoke = test_run_entry.Entry.invoke

    def run_reply(self, text):
        script = test_run_entry.FAKE.replace('print("STATUS: done\\nEVIDENCE: Edited the button")',
                                              "print(" + repr(text) + ")")
        (self.root / "agent.py").write_text(script)
        self.repo.commit("fake reply")

    def start(self, code):
        return self.invoke("--task", "simplify locally", "--feature", "local", "--route", "quick",
                           "--scope", "ui/button label", "--launcher", "fake:agent.py", expected=code)

    def test_refactor_reuse_and_optional_improvement_still_verify(self):
        self.run_reply(line("proceed", summary="Extract local helper") + "\n" + NOTE + "\n" + DEFER + DONE)
        result = self.start(0)
        self.assertEqual(result["verification"]["checks"], ["Test", "Lint"])
        self.assertEqual(result["agent_calls"], 1)
        self.assertEqual([i["action"] for i in result[policy.KEY]], ["proceed", "inform", "defer"])
        self.assertEqual(result["schema_version"], 1)

    def test_authorization_preserves_work_and_recheck_cannot_approve(self):
        self.run_reply(ASK + STOP)
        first = self.start(10)
        self.assertEqual(first["status"], "approval_required")
        self.assertEqual(first["consultations"], [])
        again = self.invoke("--resume", "local", expected=10)
        self.assertEqual(first[policy.KEY], again[policy.KEY])
        self.assertEqual(again["agent_calls"], 0)
        self.assertEqual((self.root / "ui/button label").read_text(), "changed\n")

    def test_missing_prerequisite_blocks(self):
        self.run_reply(BLOCK + STOP)
        self.assertEqual(self.start(12)[policy.KEY][0]["action"], "block")

    def test_dirty_tree_is_preserved(self):
        (self.root / "agent.py").write_text("user edit")
        self.assertEqual(self.start(12)["agent_calls"], 0)
        self.assertEqual((self.root / "agent.py").read_text(), "user edit")


class Planned(unittest.TestCase):
    invoke = test_run_drive.RunDrive.invoke

    def approved(self, fx, expected):
        plan = ("--plan", "plans/f")
        preview = self.invoke(fx, 0, *plan, "--dry-run")
        return self.invoke(fx, expected, *plan, "--approve", preview["approval_digest"])

    @slow
    def test_approved_story_resumes_with_story_and_delivery_reviews(self):
        fx = Fixture(self, tickets_per_session="1")
        with fx.repo.path("plans/f/commands.md").open("a", encoding="utf-8") as commands:
            commands.write("\nStory reader: light\n")
        for path in (T1, test_run_drive.T2):
            ticket = fx.repo.path(path)
            ticket.write_text(fx.read(path).replace("Type: task", "Type: task\nLevel: 2\nStory: reader"), encoding="utf-8")
        fx.repo.commit("group reader tickets")
        script = FAKE.replace('"Status: resolved", p.read_text()', '"Status: submitted", p.read_text()')
        fx.script.write_text(script.replace(r'print("built\nSTATUS: done")', 'print(' + repr(NOTE + DONE) + ')'),
                             encoding="utf-8")
        first = self.approved(fx, 15)
        self.assertIn("Status: resolved", fx.read(T1))
        self.assertIn("Status: open", fx.read(test_run_drive.T2))
        self.assertNotIn("review", fx.counts())
        result = self.invoke(fx, 0, "--resume", "f")
        self.assertEqual(result[policy.KEY], first[policy.KEY])
        self.assertEqual(fx.counts()["review"], 2)
        self.assertTrue(result["evidence"]["reviewed"])
        self.assertEqual(fx.counts()["ticket-builder"], 2)
        self.assertIn("Status: resolved", fx.read(test_run_drive.T2))

    def test_approved_scope_stops_before_retry_and_keeps_the_change(self):
        fx = Fixture(self, SKYWRIGHTS_ON_REPAIR="allow")
        fx.repo.path(T1).write_text(fx.read(T1).replace("Type: task", "Type: task\nTouches: allowed/"), encoding="utf-8")
        fx.repo.commit("limit approved scope")
        result = self.approved(fx, 10)
        self.assertEqual(result["status"], "approval_required")
        self.assertEqual(fx.counts()["ticket-builder"], 1)
        self.assertTrue(fx.repo.path("work-01-a.txt").is_file())
        self.assertNotIn("feature-planner", fx.counts())

    def test_pending_builder_stops_before_po_and_survives_resume(self):
        fx = Fixture(self, SKYWRIGHTS_ON_ASK_USER="po", SKYWRIGHTS_ON_REPAIR="allow")
        fx.script.write_text(FAKE.replace('print("built\\nSTATUS: done")', "print(" + repr(ASK + STOP) + ")"))
        first = self.approved(fx, 10)
        self.assertEqual(first["status"], "approval_required")
        again = self.invoke(fx, 10, "--resume", "f")
        self.assertEqual(again[policy.KEY], first[policy.KEY])
        self.assertEqual(fx.counts()["ticket-builder"], 1)
        self.assertNotIn("flow-po", fx.counts())
        self.assertTrue(fx.repo.path("work-01-a.txt").is_file())

    @slow
    def test_approved_reuse_and_debt_across_tickets(self):
        fx = Fixture(self)
        fx.script.write_text(FAKE.replace('print("built\\nSTATUS: done")', "print(" + repr(NOTE + "\n" + DEFER + DONE) + ")"))
        result = self.approved(fx, 0)
        self.assertEqual(result["status"], "completed")
        self.assertEqual(len(result[policy.KEY]), 2)
        self.assertEqual(fx.read("plans/f/followups.md").count("Legacy cleanup"), 1)
