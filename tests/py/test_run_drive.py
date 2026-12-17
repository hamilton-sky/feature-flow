"""Exercise the real pinned driver through the run interface in a disposable checkout."""

import json
import subprocess
import sys
import unittest

from test_drive import Fixture, T1, T2

from feature_flow.commands import drive_session


class RunDrive(unittest.TestCase):
    def invoke(self, fx, expected, *args):
        done = subprocess.run([sys.executable, "-m", "feature_flow", "run", "--non-interactive",
                               "--launcher", fx.fake(), *args], env=fx.env(), cwd=fx.repo.dir,
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=300)
        folder = fx.repo.path(".feature-flow/state")
        if drive_session.path(folder, "f").is_file():
            secrets = drive_session.read(folder, "f")
            for key in ("FLOW_TRUST", "FLOW_SESSION"):
                leaked = secrets[key] in done.stderr or secrets[key] in done.stdout
                self.addCleanup(self.assertFalse, leaked, key + " leaked into CI output")
        self.assertEqual(done.returncode, expected, done.stdout)
        result = json.loads(done.stdout)
        self.assertEqual(result["exit_code"], expected)
        return result

    def test_preview_approval_handoff_and_resume(self):
        fx = Fixture(self, FLOW_TICKETS_PER_SESSION="1")
        with fx.repo.path("plans/f/commands.md").open("a") as handle:
            handle.write("\nLanes: 2\n")
        fx.repo.commit("interactive lanes, serial driver")
        folder = fx.repo.path(".feature-flow/state")
        plan = ("--plan", "plans/f")
        preview = self.invoke(fx, 0, *plan, "--dry-run")
        self.assertEqual(preview["status"], "preview")
        self.assertFalse(folder.exists())
        self.assertEqual(fx.calls(), [])
        first = self.invoke(fx, 15, *plan, "--approve", preview["approval_digest"])
        self.assertEqual(first["status"], "paused")
        self.assertIn("HANDOFF", drive_session.read(folder, "f"))
        self.assertIn("Status: resolved", fx.read(T1))
        self.assertIn("Status: open", fx.read(T2))
        wrong = subprocess.run([sys.executable, "-m", "feature_flow", "run", "--resume", "f", "--dry-run"],
                               cwd=fx.repo.dir, env=fx.env(), stdin=subprocess.DEVNULL, capture_output=True, text=True)
        self.assertEqual(wrong.returncode, 12, wrong.stdout)
        self.assertIn("original execution mode", json.loads(wrong.stdout)["reason"])
        calls = fx.calls()
        fx.extra["FLOW_TICKETS"] = "changed"
        self.assertEqual(self.invoke(fx, 12, "--resume", "f")["status"], "blocked")
        del fx.extra["FLOW_TICKETS"]
        again = self.invoke(fx, 0, "--resume", "f", "--dry-run")
        self.assertEqual(again["source"], "session")
        self.assertEqual(fx.calls(), calls)
        final = self.invoke(fx, 0, "--resume", "f")
        self.assertEqual(final["status"], "completed")
        self.assertNotIn("HANDOFF", drive_session.read(folder, "f"))
        self.assertIn("Status: resolved", fx.read(T2))
        self.assertEqual(fx.counts()["ticket-builder"], 2)

    def test_project_command_change_invalidates_plan_approval(self):
        fx = Fixture(self)
        fx.repo.path("plans/f/commands.md").rename(fx.repo.path(".feature-flow/commands.md"))
        fx.repo.commit("project commands")
        plan = ("--plan", "plans/f")
        preview = self.invoke(fx, 0, *plan, "--dry-run")
        with fx.repo.path(".feature-flow/commands.md").open("a", encoding="utf-8") as out:
            out.write("\n# changed after review\n")
        fx.repo.commit("new configuration")
        stale = self.invoke(fx, 10, *plan, "--approve", preview["approval_digest"])
        self.assertEqual(stale["status"], "approval_required")
        self.assertNotEqual(stale["approval_digest"], preview["approval_digest"])
        self.assertEqual(fx.calls(), [])
        self.assertFalse(fx.repo.path(".feature-flow/state/session-f").exists())

    def test_plan_authority_includes_ticket_directory_and_gate(self):
        import shutil
        fx = Fixture(self)
        plan = ("--plan", "plans/f", "--dry-run")
        shutil.copytree(fx.repo.path("plans/f/tasks"), fx.repo.path("plans/f/issues"))
        fx.repo.commit("two ticket layouts")
        original = self.invoke(fx, 0, *plan)
        fx.extra["FLOW_TICKETS"] = "issues"
        self.assertNotEqual(original["approval_digest"], self.invoke(fx, 0, *plan)["approval_digest"])
        for path in ("../g/tasks", str(fx.repo.path("plans/f/tasks"))):
            fx.extra["FLOW_TICKETS"] = path
            self.assertEqual(self.invoke(fx, 12, *plan)["status"], "blocked")
        fx.extra.clear()
        with fx.repo.path("plans/f/commands.md").open("a") as handle:
            handle.write("\nGate: OFF   UNSAFE\n")
        self.assertEqual(self.invoke(fx, 12, *plan)["status"], "blocked")
        self.assertEqual(fx.calls(), [])
