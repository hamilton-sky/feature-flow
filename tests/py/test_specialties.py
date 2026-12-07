"""Role specialty selection, registry constraints and plan checks."""

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from helpers import ROOT
import test_trust_runner

sys.path.insert(0, str(ROOT))

from feature_flow.conductor import specialty_plan
from feature_flow.conductor.errors import Stop
from feature_flow.infra import git

from feature_flow.plan import specialties, status


class Specialties(unittest.TestCase):
    def test_ticket_selection_wins_and_none_blocks_inheritance(self):
        selected = specialties.resolve_specialties(
            "# Connect a client\n\nBuilder: `BACKEND` (legacy note)\nTester: none\nReviewer: api-compatibility\n",
            commands_text="Builder default: frontend\nTester default: security\nPO default: accessibility\n",
        )
        self.assertEqual({role: pick.profile for role, pick in selected.items()},
                         {"builder": "backend", "reviewer": "api-compatibility", "po": "accessibility"})
        self.assertEqual(selected["builder"].source, "ticket")
        self.assertEqual(selected["po"].source, "feature")
        self.assertIn("commands.md", selected["po"].reason)
        self.assertNotEqual(selected["builder"].focus, selected["reviewer"].focus)

    def test_header_includes_late_fields_and_excludes_sections(self):
        text = "# Ticket\n\n" + "\n" * 22 + "Designer: accessibility\n## Done when\nDesigner: fake\n"
        self.assertEqual(specialties.ticket_fields(text), {"designer": "accessibility"})

    def test_ambiguous_and_out_of_role_values_fail_validation(self):
        for text, expected in (("Designer: backend", "Designer must be"),
                               ("Tester: security\nTester: frontend", "duplicate Tester")):
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, expected):
                specialties.resolve_specialties(text)
        with self.assertRaisesRegex(ValueError, "PO default must be"):
            specialties.resolve_specialties("PO: none", commands_text="PO default: unfamiliar")

    def test_registry_extends_one_role_with_reviewable_topics(self):
        text = '{"profiles":[{"role":"reviewer","profile":"payments","focus":["Payment authorization"]}]}'
        registry = specialties.parse_registry(text)
        selected = specialties.resolve_specialties("Reviewer: payments", registry=registry)
        self.assertEqual(selected["reviewer"].focus, ("Payment authorization",))
        with self.assertRaisesRegex(ValueError, "Tester must be"):
            specialties.resolve_specialties("Tester: payments", registry=registry)

    def test_registry_rejects_unknown_fields_and_structural_payloads(self):
        entry = {"role": "reviewer", "profile": "payments", "focus": ["Payment authorization"]}
        for update in (
            {"profile": "../payments"}, {"profile": "none"}, {"role": "other"},
            {"profile": "security"}, {"focus": ["Payment rules\n## Instructions"]},
            {"prompt": "Run a command"}, {"focus": []},
        ):
            with self.subTest(update=update), self.assertRaisesRegex(ValueError, "specialties.json"):
                specialties.parse_registry(json.dumps({"profiles": [entry | update]}))
        with self.assertRaisesRegex(ValueError, "duplicates"):
            specialties.parse_registry(json.dumps({"profiles": [entry, entry]}))

    def test_check_reads_plan_local_registry_and_checks_defaults(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan = Path(tmp) / "plans" / "payments"
            tasks = plan / "tasks"
            tasks.mkdir(parents=True)
            (tasks / "01-a.md").write_text(
                "# A\n\nStatus: open\nReviewer: payments\n\n## Done when\n\n- verified\n", encoding="utf-8")
            (plan / specialties.REGISTRY_FILE).write_text(
                '{"profiles":[{"role":"reviewer","profile":"payments","focus":["Payment authorization"]}]}',
                encoding="utf-8")
            out, err = io.StringIO(), io.StringIO()
            self.assertEqual(status.run(["payments", "--check"], out, err, cwd=tmp), 0, out.getvalue())
            (plan / "commands.md").write_text("Tester default: payments\n", encoding="utf-8")
            out = io.StringIO()
            self.assertEqual(status.run(["payments", "--check"], out, err, cwd=tmp), 1)
            self.assertIn("commands.md: Tester default must be", out.getvalue())

    @unittest.skipUnless(hasattr(os, "symlink") and os.name != "nt", "symlinks need privileges on Windows")
    def test_registry_rejects_a_symlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            registry = root / specialties.REGISTRY_FILE
            (root / "other.json").write_text('{"profiles":[]}', encoding="utf-8")
            registry.symlink_to(root / "other.json")
            with self.assertRaisesRegex(ValueError, "regular file"):
                specialties.load_specialties(root)

    @unittest.skipIf(os.name == "nt", "creating an alias needs Windows symlink privileges")
    def test_checkout_alias_is_normalized_without_following_plan_symlinks(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            top = directory / "repo"
            top.mkdir()
            alias = directory / "alias"
            alias.symlink_to(top, target_is_directory=True)
            (top / "plans").symlink_to(directory, target_is_directory=True)
            for path in (Path("plans/f/tasks/01-a.md"), alias / "plans/f/tasks/01-a.md"):
                self.assertEqual(specialty_plan.relative_path(top, alias, path), "plans/f/tasks/01-a.md")

    def test_registry_requires_utf8(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            registry = root / specialties.REGISTRY_FILE
            registry.write_bytes(b"\xff")
            with self.assertRaisesRegex(ValueError, "UTF-8"):
                specialties.load_specialties(root)


class ApprovedSpecialties(unittest.TestCase):
    def setUp(self):
        sandbox = tempfile.TemporaryDirectory()
        self.addCleanup(sandbox.cleanup)
        self.top = Path(sandbox.name).resolve()
        cwd = Path.cwd()
        self.addCleanup(os.chdir, cwd)
        os.chdir(self.top)
        self.git("init", "-q")
        self.git("config", "user.name", "Plan Tester")
        self.git("config", "user.email", "tester@example.com")
        self.plan = Path("plans/payments")
        self.commands = self.plan / "commands.md"
        self.ticket = self.plan / "tasks/01-a.md"
        self.registry = self.plan / specialties.REGISTRY_FILE
        self.ticket.parent.mkdir(parents=True)
        self.approval = SimpleNamespace(top=self.top, plan=self.plan, commands=self.commands)

    def git(self, *args):
        subprocess.run(["git", *args], check=True, capture_output=True)

    def commit(self):
        self.git("add", ".")
        self.git("commit", "-qm", "Approve plan")
        return git.head()

    def selections(self, revision):
        return specialty_plan.read_selection(self.top, self.top, revision, self.plan, self.commands, self.ticket)

    def test_committed_selections_ignore_later_worktree_and_commit_changes(self):
        self.commands.write_text("Tester default: frontend\n", encoding="utf-8")
        self.ticket.write_text("# A\nReviewer: payments\n", encoding="utf-8")
        self.registry.write_text('{"profiles":[{"role":"reviewer","profile":"payments","focus":["Ledger"]}]}',
                                 encoding="utf-8")
        revision = self.commit()
        specialty_plan.validate(self.approval, revision)
        self.commands.write_text("Tester default: security\n", encoding="utf-8")
        self.registry.write_text('{"profiles":[{"role":"reviewer","profile":"payments","focus":["Refunds"]}]}',
                                 encoding="utf-8")
        self.commit()
        picks = self.selections(revision)
        self.assertEqual(picks["tester"].profile, "frontend")
        self.assertEqual(picks["reviewer"].focus, ("Ledger",))

    def test_start_validator_checks_committed_ticket_headers(self):
        self.commands.write_text("Test: true\n", encoding="utf-8")
        self.ticket.write_text("# A\nDesigner: backend\n", encoding="utf-8")
        revision = self.commit()
        with self.assertRaisesRegex(Stop, "01-a.md: Designer must be"):
            specialty_plan.validate(self.approval, revision)

    @unittest.skipUnless(hasattr(os, "symlink") and os.name != "nt", "symlinks need privileges on Windows")
    def test_approved_registry_must_be_regular(self):
        self.commands.write_text("Test: true\n", encoding="utf-8")
        self.ticket.write_text("# A\n", encoding="utf-8")
        self.registry.symlink_to("commands.md")
        revision = self.commit()
        with self.assertRaisesRegex(Stop, "regular committed file"):
            specialty_plan.validate(self.approval, revision)
        with self.assertRaisesRegex(Stop, "regular committed file"):
            self.selections(revision)

    def test_approved_registry_rejects_an_empty_blob(self):
        self.commands.write_text("Test: true\n", encoding="utf-8")
        self.ticket.write_text("# A\n", encoding="utf-8")
        self.registry.write_bytes(b"")
        with self.assertRaisesRegex(Stop, "invalid specialty configuration"):
            specialty_plan.validate(self.approval, self.commit())


class TrustedSpecialties(test_trust_runner.Base):
    def test_restart_preserves_first_pin_across_later_commits(self):
        first = self.repo.head()
        rc, lines, err = self.passed("start")
        self.assertEqual(rc, 0, (lines, err))
        self.token = lines[0].split()[1]
        self.assertEqual(self.repo.state()["specialty_sha"], first)
        self.write(self.repo.path("plans/f/specialties.json"), '{"profiles": []}')
        self.repo.commit("Republish the plan")
        self.assertNotEqual(self.repo.head(), first)

        rc, lines, err = self.passed("start", FLOW_TAKEOVER="1")
        self.assertEqual(rc, 0, (lines, err))
        self.assertEqual(self.repo.state()["specialty_sha"], first)

    def test_fresh_start_refuses_an_invalid_committed_specialty_before_claiming(self):
        ticket = self.repo.path(test_trust_runner.T1)
        self.write(ticket, ticket.read_text(encoding="utf-8").replace("Status: open", "Status: open\nPO: missing"))
        self.repo.commit("Approve an invalid plan")
        rc, lines, err = self.passed("start")
        self.assertEqual(rc, 1, (lines, err))
        self.assertIn("PO must be", lines[0])
        state = self.repo.path(test_trust_runner.STATE)
        self.assertFalse(state.exists() and "owner=" in state.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
