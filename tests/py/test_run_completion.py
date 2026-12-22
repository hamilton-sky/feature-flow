"""Completion evidence survives handoffs and is checked against the current checkout."""

import json
import subprocess
import sys
import unittest

from helpers import slow
from test_drive import Fixture, T1, T2


class RunCompletion(unittest.TestCase):
    def invoke(self, fx, *args, ci=True):
        done = subprocess.run(
            [sys.executable, "-m", "skywrights", "run", *(["--ci"] if ci else []),
             "--launcher", fx.fake(), *args],
            cwd=fx.repo.dir, env=fx.env(), stdin=subprocess.DEVNULL,
            capture_output=True, text=True, timeout=300,
        )
        result = json.loads(done.stdout)
        self.assertEqual(result["exit_code"], done.returncode, result)
        return result

    def start(self, fx, cadence, ci=True):
        config = fx.repo.path("plans/f/commands.md")
        with config.open("a", encoding="utf-8") as out:
            out.write(f"\nGate: {cadence}\n")
        fx.repo.path("t.py").write_text(
            "import os\n"
            "from pathlib import Path\n"
            "with Path('.skywrights/state/check-runs.txt').open('a') as out:\n"
            "    out.write('ran\\n')\n"
            "assert not Path('regression.txt').exists()\n"
            "assert os.environ.get('APP_CONFIG') != 'broken'\n"
            "print('TAP version 13\\nok 1\\n1..1')\n",
            encoding="utf-8")
        fx.repo.commit("observe verification")
        plan = ("--plan", "plans/f")
        preview = self.invoke(fx, *plan, "--dry-run", ci=ci)
        self.assertEqual(preview["status"], "preview", preview)
        return self.invoke(fx, *plan, "--approve", preview["approval_digest"], ci=ci)

    def checks(self, fx):
        return fx.read(".skywrights/state/check-runs.txt").count("\n")

    def test_strict_evidence_runs_a_review_of_the_whole_delivery(self):
        fx = Fixture(self, scouts="off")
        config = fx.repo.path("plans/f/commands.md")
        with config.open("a", encoding="utf-8") as out:
            out.write("\nTest evidence: required\n")
        fx.repo.path("t.py").write_text("print('TAP version 13\\nok 1\\n1..1')\n", encoding="utf-8")
        fx.repo.commit("require test evidence")
        plan = ("--plan", "plans/f")
        preview = self.invoke(fx, *plan, "--dry-run")
        final = self.invoke(fx, *plan, "--approve", preview["approval_digest"])
        self.assertTrue(final.get("feature_accepted"), final)
        self.assertIn("FEATURE-PASS", fx.read(".skywrights/state/flow-f.log"))
        self.assertEqual(final["outcome"]["revision"], fx.repo.head())

    @slow
    def test_resume_rechecks_a_new_revision_without_rebuilding_tickets(self):
        for cadence, ci in (("each", True), ("end", False)):
            with self.subTest(cadence=cadence, ci=ci):
                fx = Fixture(self)
                fx.repo.path(T2).unlink()
                first = self.start(fx, cadence, ci=ci)
                self.assertEqual(first["status"], "completed", first)
                before = self.checks(fx)
                agents = fx.counts()
                fx.repo.path("regression.txt").write_text("break the test", encoding="utf-8")
                fx.repo.commit("introduce a regression after completion")
                if ci:
                    fx.extra["gate"] = "off"
                    bypass = self.invoke(fx, "--resume", "f", ci=ci)
                    self.assertNotEqual(bypass["exit_code"], 0, bypass)
                    self.assertFalse(bypass.get("feature_accepted"), bypass)
                    del fx.extra["gate"]
                resumed = self.invoke(fx, "--resume", "f", ci=ci)
                self.assertNotEqual(resumed["exit_code"], 0, resumed)
                self.assertFalse(resumed.get("feature_accepted"), resumed)
                self.assertGreater(self.checks(fx), before)
                self.assertEqual(fx.counts(), agents)
                self.assertIn("Status: resolved", fx.read(T1))

    @slow
    def test_resume_rechecks_changed_environment_at_unchanged_revision(self):
        fx = Fixture(self)
        fx.repo.path(T2).unlink()
        first = self.start(fx, "each", ci=False)
        self.assertEqual(first["status"], "completed", first)
        head = fx.repo.head()
        before = self.checks(fx)
        fx.extra["APP_CONFIG"] = "broken"
        resumed = self.invoke(fx, "--resume", "f", ci=False)
        self.assertNotEqual(resumed["exit_code"], 0, resumed)
        self.assertFalse(resumed.get("feature_accepted"), resumed)
        self.assertEqual(fx.repo.head(), head)
        self.assertGreater(self.checks(fx), before)

    @slow
    def test_unchanged_ci_run_reuses_current_verification(self):
        fx = Fixture(self, gate_inputs="[]")
        fx.repo.path(T2).unlink()
        first = self.start(fx, "each")
        self.assertEqual(first["status"], "completed", first)
        self.assertEqual(fx.repo.porcelain(), "")
        before = self.checks(fx)
        again = self.invoke(fx, "--resume", "f")
        self.assertEqual(again["status"], "completed", again)
        self.assertEqual(self.checks(fx), before)

    @slow
    def test_ci_resume_reruns_checks_with_unknown_external_inputs(self):
        fx = Fixture(self)
        fx.repo.path(T2).unlink()
        self.assertEqual(self.start(fx, "each")["status"], "completed")
        before, workers = self.checks(fx), fx.counts()
        self.assertEqual(self.invoke(fx, "--resume", "f")["status"], "completed")
        self.assertGreater(self.checks(fx), before)
        self.assertEqual(fx.counts(), workers)

    @slow
    def test_resume_rechecks_ticket_behavior_even_when_the_full_gate_passes(self):
        fx = Fixture(self)
        fx.repo.path(T2).unlink()
        path = fx.repo.path(T1)
        path.write_text(path.read_text(encoding="utf-8").replace(
            "## Answer", '```check\n$ "%s" -c "import os; assert os.environ.get(\'TICKET_CONFIG\') != \'broken\'"\n'
            "```\n\n## Answer" % sys.executable), encoding="utf-8")
        first = self.start(fx, "each", ci=False)
        self.assertEqual(first["status"], "completed", first)
        fx.extra["TICKET_CONFIG"] = "broken"
        resumed = self.invoke(fx, "--resume", "f", ci=False)
        self.assertNotEqual(resumed["exit_code"], 0, resumed)
        self.assertFalse(resumed.get("feature_accepted"), resumed)
        self.assertIn("ticket 01-a failed done when", fx.read(".skywrights/state/result-f.json"))

    @slow
    def test_first_completion_rechecks_earlier_ticket_on_integrated_revision(self):
        fx = Fixture(self)
        path = fx.repo.path(T1)
        path.write_text(path.read_text(encoding="utf-8").replace(
            "## Answer", '```check\n$ "%s" -c "from pathlib import Path; assert not Path(\'work-02-b.txt\').exists()"\n'
            "```\n\n## Answer" % sys.executable), encoding="utf-8")
        result = self.start(fx, "each")
        self.assertFalse(result.get("feature_accepted"), result)
        self.assertNotEqual(result["exit_code"], 0)
        self.assertIn("ticket 01-a failed done when", fx.read(".skywrights/state/result-f.json"))

    @slow
    def test_a_manual_resolution_during_handoff_cannot_skip_a_ticket(self):
        for cadence in ("each", "end"):
            with self.subTest(cadence=cadence):
                fx = Fixture(self, tickets_per_session="1")
                first = self.start(fx, cadence)
                self.assertEqual((first["status"], first["exit_code"]), ("paused", 15), first)
                fx.repo.set_status(T2, "resolved")
                fx.repo.commit("manually resolve the unstarted ticket")
                blocked = self.invoke(fx, "--resume", "f")
                self.assertNotEqual(blocked["exit_code"], 0, blocked)
                self.assertFalse(blocked.get("feature_accepted"), blocked)
                fx.repo.set_status(T2, "wontfix" if cadence == "each" else "parked")
                fx.repo.commit("manually park the unstarted ticket")
                skipped = self.invoke(fx, "--resume", "f")
                self.assertNotEqual(skipped["exit_code"], 0, skipped)
                self.assertFalse(skipped.get("feature_accepted"), skipped)
                self.assertIn("Status: resolved", fx.read(T1))
                self.assertEqual(fx.counts()["ticket-builder"], 1)
                fx.repo.set_status(T2, "open")
                fx.repo.commit("reopen the unstarted ticket")
                complete = self.invoke(fx, "--resume", "f")
                self.assertEqual(complete["status"], "completed", complete)
                self.assertTrue(complete["feature_accepted"])
                self.assertEqual(fx.counts()["ticket-builder"], 2)
                self.assertTrue(fx.repo.path("work-02-b.txt").is_file())

    @unittest.skipIf(sys.platform == "win32", "POSIX executable")
    @slow
    def test_resume_rechecks_a_replaced_ticket_verifier(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as folder:
            tool = Path(folder) / "verify-ticket"
            tool.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            tool.chmod(0o755)
            fx = Fixture(self, gate_inputs="[]")
            fx.repo.path(T2).unlink()
            ticket = fx.repo.path(T1)
            ticket.write_text(ticket.read_text(encoding="utf-8").replace(
                "## Answer", '```check\n$ "%s"\n```\n\n## Answer' % tool), encoding="utf-8")
            self.assertEqual(self.start(fx, "each")["status"], "completed")
            head = fx.repo.head()
            tool.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
            resumed = self.invoke(fx, "--resume", "f")
            self.assertNotEqual(resumed["exit_code"], 0, resumed)
            self.assertEqual(fx.repo.head(), head)
            self.assertIn("ticket 01-a failed done when", fx.read(".skywrights/state/result-f.json"))
