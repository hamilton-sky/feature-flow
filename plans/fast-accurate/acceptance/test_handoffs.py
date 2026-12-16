"""External checks for the three user-visible contracts in the fast-accurate plan."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT), str(ROOT / "tests/py")]
import test_tester_drive as fixture
from feature_flow.conductor import prompts, contract


class Handoffs(unittest.TestCase):
    def starting_tests(self, program):
        drive = fixture.TesterDrive()
        self.addCleanup(drive.doCleanups)
        drive.setup()
        self.assertTrue(drive.flow("next")[1].startswith("TEST "))
        drive.write_tests(program)
        return drive.flow("next")[1].split()[0]

    def test_broken_harness_is_not_evidence(self):
        self.assertEqual(self.starting_tests("import nonexistent_test_support_ff\n"), "TEST")

    def test_unexplained_failure_needs_diagnosis(self):
        self.assertEqual(self.starting_tests("raise SystemExit(1)\n"), "TEST")

    def test_mixed_suite_needs_criteria(self):
        self.assertEqual(self.starting_tests(
            "import unittest\nclass Cases(unittest.TestCase):\n"
            "    def test_a(self): self.assertEqual(1, 1)\n"
            "    def test_b(self): self.assertEqual(1, 2)\nunittest.main()\n"), "TEST")

    def test_schedule_uses_the_plan_and_preserves_conflicts(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan = Path(tmp) / "plans/f"
            folder = plan / "tasks"
            folder.mkdir(parents=True)
            for count, group, starts in (("1", True, "1 starting: 01"), ("auto", True, "1 starting: 01"),
                                         ("auto", False, "2 starting: 01, 02"), ("4", False, "2 starting: 01, 02")):
                (plan / "commands.md").write_text("Mode: feature\nLanes: %s\nTest: true\n%s" %
                                                (count, "Story ui: strict\n" if group else ""))
                for i, (path, deps) in enumerate((("bench/tool.py", ""), ("feature_flow/gate.py", ""),
                                                 ("feature_flow/ui.py", ""), ("ui/watch.py", "03"),
                                                 ("README.md", "01"), ("verify/", "01, 02, 03, 04, 05")), 1):
                    (folder / ("%02d-task.md" % i)).write_text(
                        "# Ticket\nStatus: open\nLevel: 3\nTouches: %s, tests/test_%s.py\nBlocked by: %s\n%s" %
                        (path, i, deps, "Story: ui\n" if group and 2 <= i <= 4 else ""))
                env = {k: v for k, v in os.environ.items() if not k.startswith("FLOW_")}
                out = subprocess.check_output([sys.executable, str(ROOT / "scripts/flow-status.py"), "f", "--width"],
                                              cwd=tmp, env=env, text=True)
                self.assertIn("3 ready, 2 compatible, " + starts, out)
                self.assertIn("03 waits for 02", out)

    def test_assigned_builder_keeps_its_work(self):
        msg = prompts.build("build", ROOT / "scripts", "f", "plans/f/tasks/02-ui.md", "02", "abc",
                            workdir=("/tmp/second", "ff/f/02"))
        self.assertIn("build ticket 02", msg[:600])
        self.assertNotIn("Trust it over the original plan", msg)
        self.assertNotIn("Exit 0: the path printed is your ticket", msg)

    def test_reviewer_can_ask_and_reuse_verified_proof(self):
        msg = prompts.build("review", ROOT / "scripts", "f", "plans/f/tasks/02-ui.md", "02", "abc")
        self.assertIn("REVIEW: ASK", contract.ending("reviewer"))
        self.assertIn("same command", msg)
        self.assertNotIn("re-run every Done when yourself", msg)
        self.assertFalse(contract.parse("STATUS: ask\nEVIDENCE: inconsistent requirements\n"
                                        "ASK: architect\nREVIEW: ASK architect", "reviewer").problem)
