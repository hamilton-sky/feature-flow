"""Drive a brief through the conductor into a plan, the same way on Linux, macOS and Windows.

The BUILD then REVIEW hand-out of a two-ticket plan is the golden transcript in test_golden.py.
The plan's commands use the interpreter running this test, so they work wherever the suite runs.
"""

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import helpers

ROOT = Path(__file__).resolve().parents[2]

TICKET_TEXT = ("# %s\n\nType: task\nStatus: %s\nBlocked by: %s\nTest first: no\n\n\nbody\n\n"
               "## Done when\n\n- x\n\n## Answer\n")

# Double quotes, which both bash -c and cmd.exe read; shlex.quote's single quotes break cmd.exe.
PYTHON = '"%s"' % sys.executable
COMMANDS = ("# Commands: f\n\n"
            "Build: `%s -c \"pass\"`\n"
            "Smoke: `%s -c \"pass\"`\n"
            "Test: `%s -c \"pass\"`\n") % ((PYTHON,) * 3)


class PlanDrive(unittest.TestCase):
    """The bar: a brief becomes a committed plan through the conductor, and
    the session then starts building it. The test writes the draft where the planner would."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        for folder in ("scripts", "skywrights", "guides", "agents"):
            dest = self.dir / folder if folder in ("scripts", "skywrights") else self.dir / ".skywrights" / folder
            shutil.copytree(str(ROOT / folder), str(dest), ignore=shutil.ignore_patterns("__pycache__"))
        for args in (["init", "-q"], ["config", "user.email", "t@t"], ["config", "user.name", "t"],
                     ["config", "core.autocrlf", "false"], ["add", "-A"], ["commit", "-qm", "init"]):
            self.git(*args)

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args):
        return subprocess.run(["git"] + list(args), cwd=str(self.dir), stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True, check=True).stdout.strip()

    def flow(self, *args, **env):
        full = helpers.clean_environ()
        full["trusted"] = "1"
        full.update(env)
        result = subprocess.run([sys.executable, "scripts/flow.py", "csv"] + list(args), cwd=str(self.dir),
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, env=helpers.pack(full),
                                encoding="utf-8")
        return result.returncode, result.stdout.strip()

    def test_a_brief_becomes_a_plan_that_starts(self):
        self.assertEqual(self.flow("start"), (0, "PLAN"))
        brief = self.dir / ".skywrights" / "state" / "brief-csv.md"
        brief.write_text("Feature: csv\nWhat: export as CSV\nThe bar: `python -c pass` exits 0\n", encoding="utf-8")
        rc, out = self.flow("plan-prompt", ".skywrights/state/brief-csv.md")
        self.assertEqual(rc, 0, out)
        self.assertTrue(out.startswith("Your task: plan the feature"), out[:80])
        self.assertIn("You are the planner.", out)

        draft = self.dir / ".skywrights" / "state" / "draft" / "csv"
        for slug, title, blocked in (("01-a", "A", "—"), ("02-b", "B", "01")):
            (draft / "tasks" / ("%s.md" % slug)).write_text(
                (TICKET_TEXT % (title, "open", blocked)).replace("Test first: no\n", "Test first: no\nCheck: none a fixture\n", 1),
                encoding="utf-8")
        for name, text in (("spec.md", "# Spec\nGrouping: tickets separate checks\n"), ("map.md", "# Map: csv\n"), ("learnings.md", "# Learnings\n"),
                           ("commands.md", COMMANDS)):
            (draft / name).write_text(text, encoding="utf-8")
        rc, out = self.flow("plan-review-prompt")
        self.assertEqual(rc, 0, out)
        self.assertTrue(out.startswith("Your task: review the draft plan"), out[:80])
        self.assertIn("You are the plan reviewer", out)
        self.assertEqual(self.git("status", "--porcelain"), "")

        self.assertEqual(self.flow("plan-accept"), (0, "OK plans/csv"))
        self.git("add", "plans/csv")
        self.git("commit", "-qm", "docs(csv): plan")
        rc, out = self.flow("start")
        self.assertEqual(rc, 0, out)
        self.assertEqual(out.split()[0], "OK", out)
        rc, out = self.flow("next", session=out.split()[1])
        self.assertTrue(out.startswith("BUILD plans/csv/tasks/01-a.md 01 "), out)


if __name__ == "__main__":
    unittest.main()
