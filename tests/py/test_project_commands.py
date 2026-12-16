"""One committed commands file can serve multiple plans without changing a legacy plan."""

import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import helpers

sys.path.insert(0, str(helpers.ROOT))
from feature_flow.conductor import modefit, plan_steps, settings
from feature_flow.conductor.errors import Stop
from feature_flow.conductor.facade import Conductor
from feature_flow.infra import plan_approval
from feature_flow.pages import flow_plan
from feature_flow.plan import commands, lint
from feature_flow.verify import gate


class ProjectCommands(unittest.TestCase):
    def setUp(self):
        self.repo = helpers.Repo()
        self.addCleanup(self.repo.close)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.repo.dir)
        self.plan = Path("plans/f")
        self.local = self.plan / "commands.md"
        self.local.unlink()
        self.shared = commands.project()
        self.shared.parent.mkdir()
        self.shared.write_text("Test: echo verified\nSensitive: secure/\n", encoding="utf-8")
        (self.plan / "spec.md").write_text("# Spec\nMode: small\n", encoding="utf-8")
        self.repo.commit("share checks")

    def test_project_checks_are_used_by_lint_and_gate(self):
        errors, _ = lint.plan_problems(self.plan)
        self.assertFalse([e for e in errors if "commands.md" in e], errors)
        results = []
        self.assertEqual(gate.run("f", lambda s: None, self.fail, outcomes=results), 0)
        self.assertEqual([r.key for r in results], ["Test"])

    def test_modes_are_feature_specific_and_page_edits_never_mutate_project_commands(self):
        original = self.shared.read_bytes()
        self.assertEqual(plan_steps.resolve_mode("f", environ={}), "small")
        self.assertEqual(settings.Settings.load("f", {}).mode, "small")
        self.assertEqual(modefit.plan_mode(self.plan), "small")
        modefit.set_mode(self.plan, "careful")
        self.assertEqual(flow_plan.Plan(self.plan).mode(), "careful")
        flow_plan.apply_picks(self.plan, {"profile": "feature"})
        self.assertEqual(settings.Settings.load("f", {}).mode, "feature")
        self.assertEqual(self.shared.read_bytes(), original)
        self.assertFalse(self.local.exists())

    def test_approval_binds_the_shared_file_unless_the_plan_is_legacy(self):
        original = plan_approval.digest(self.plan, "f")
        self.shared.write_text("Test: echo new\n", encoding="utf-8")
        self.assertNotEqual(original, plan_approval.digest(self.plan, "f"))
        self.local.write_text("Test: echo legacy\nMode: fix\n", encoding="utf-8")
        legacy = plan_approval.digest(self.plan, "f")
        self.shared.unlink()
        self.assertEqual(legacy, plan_approval.digest(self.plan, "f"))
        self.assertEqual(settings.Settings.load("f", {}).mode, "fix")

    def test_changed_settings_or_plan_override_stop_the_next_call(self):
        code, out = self.repo.flow("start", FLOW_HEALTH="off")
        self.assertEqual(code, 0, out)
        token = out.split()[1]
        self.shared.write_text("Test: echo changed\n", encoding="utf-8")
        self.assertIn("changed since approval", self.repo.flow("next", FLOW_SESSION=token)[1])
        self.local.write_text("Test: echo override\n", encoding="utf-8")
        self.assertIn("restore the approved", self.repo.flow("next", FLOW_SESSION=token)[1])

    def test_nested_gate_and_conductor_cannot_miss_shared_verification(self):
        folder = Path("web")
        folder.mkdir()
        errors = []
        self.assertEqual(gate.run("f", self.fail, errors.append, cwd=folder), 2)
        self.assertIn("repository root", errors[0])
        os.chdir(folder)
        self.assertEqual(settings.Settings.load("f", {}, cwd=self.repo.dir).mode, "small")
        with patch.dict(os.environ), self.assertRaisesRegex(Stop, "repository root"):
            Conductor("f", "scripts")

    def test_override_cannot_change_the_effective_mode_at_start_or_after_approval(self):
        self.assertIn("effective mode", self.repo.flow("start", FLOW_MODE="feature")[1])
        code, out = self.repo.flow("start", FLOW_HEALTH="off")
        self.assertEqual(code, 0, out)
        code, out = self.repo.flow("next", FLOW_SESSION=out.split()[1], FLOW_PROFILE="standard")
        self.assertIn("effective mode", out)

    def test_lane_uses_its_own_spec_for_the_mode_check(self):
        with patch.dict(os.environ):
            conductor = Conductor("f", "scripts")
            conductor.check_project_commands()
            lane = Path("lane")
            commands.project(lane).parent.mkdir(parents=True)
            commands.project(lane).write_bytes(self.shared.read_bytes())
            (lane / self.plan).mkdir(parents=True)
            (lane / self.plan / "spec.md").write_text("Mode: fix\n", encoding="utf-8")
            with self.assertRaisesRegex(Stop, "effective mode"):
                conductor.check_project_commands(lane)
