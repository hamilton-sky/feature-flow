"""The handoff's resume line is a command that works as printed, and a reset has a supported way back."""

import json
import re
import shlex
import subprocess
import sys
import unittest

from helpers import ticket_text
from test_drive import Fixture, HANDOFF
import test_run_completion


class ResumeLine(unittest.TestCase):
    invoke = test_run_completion.RunCompletion.invoke

    def run_line(self, fx, line):
        argv = shlex.split(line)
        self.assertEqual(argv[:2], ["skywrights", "run"], line)
        done = subprocess.run([sys.executable, "-m", "skywrights", *argv[1:]], cwd=fx.repo.dir, env=fx.env(),
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=300)
        return json.loads(done.stdout)

    def printed(self, fx):
        return re.search(r"## Resume\n\n(.*)\n", fx.read(HANDOFF)).group(1)

    def start(self, fx, ci):
        plan = ("--plan", "plans/f")
        preview = self.invoke(fx, *plan, "--dry-run", ci=ci)
        return self.invoke(fx, *plan, "--approve", preview["approval_digest"], ci=ci)

    def test_the_printed_line_repeats_the_launcher_and_resumes(self):
        for ci in (True, False):
            with self.subTest(ci=ci):
                fx = Fixture(self, tickets_per_session="1", scouts="off")
                first = self.start(fx, ci)
                self.assertEqual(first["exit_code"], 15, first)
                line = self.printed(fx)
                self.assertIn("--launcher " + shlex.quote(fx.fake()), line)
                self.assertEqual("--ci" in line, ci, line)
                resumed = self.run_line(fx, line)
                self.assertEqual((resumed["status"], resumed["exit_code"]), ("completed", 0), resumed)

    def test_a_reset_run_starts_again_from_the_plan(self):
        fx = Fixture(self, tickets_per_session="1", scouts="off")
        first = self.start(fx, True)
        self.assertEqual(first["exit_code"], 15, first)
        done = subprocess.run([sys.executable, "-m", "skywrights", "reset", "f"], cwd=fx.repo.dir, env=fx.env(),
                              capture_output=True, text=True, timeout=300)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        preview = self.invoke(fx, "--plan", "plans/f", "--dry-run")
        self.assertEqual(preview["status"], "preview", preview)
        again = self.invoke(fx, "--plan", "plans/f", "--approve", preview["approval_digest"])
        self.assertEqual((again["status"], again["exit_code"]), ("completed", 0), again)
        self.assertEqual(again["delivery_base"], first["delivery_base"])  # the end review still covers the first ticket
        self.assertIn("FEATURE-PASS", fx.read(".skywrights/state/flow-f.log"))
        self.assertEqual(fx.counts()["ticket-builder"], 2)  # the resolved ticket was kept, only the open one was built
        self.assertTrue(list(fx.repo.path(".skywrights/state").glob("reset-f-*/delivery-f.json")))

    def test_the_replan_prompt_needs_no_token_and_changes_nothing(self):
        fx = Fixture(self, tickets_per_session="1", scouts="off")
        fx.repo.path("plans/f/tasks/03-c.md").write_text(ticket_text("C", "open", "02"), encoding="utf-8")
        fx.repo.commit("a third ticket")
        self.assertEqual(self.start(fx, True)["exit_code"], 15)
        folder = fx.repo.path(".skywrights/state")
        before = {p.name: p.read_bytes() for p in folder.iterdir() if p.is_file()}
        head = fx.repo.head()

        def ask(*args):
            return subprocess.run([sys.executable, "-m", "skywrights", "run", *args], cwd=fx.repo.dir, env=fx.env(),
                                  stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=300)
        done = ask("--resume", "f", "--replan-prompt")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("The open tickets", done.stdout)
        self.assertIn("plans/f/tasks/02-b.md", done.stdout)
        self.assertIn("plans/f/tasks/03-c.md", done.stdout)
        self.assertNotIn("- `plans/f/tasks/01-a.md`", done.stdout)
        self.assertEqual({p.name: p.read_bytes() for p in folder.iterdir() if p.is_file()}, before)
        self.assertEqual((fx.repo.head(), fx.repo.porcelain()), (head, ""))
        for refused in (("--resume", "f", "--replan-prompt", "--approve", "0" * 64), ("--plan", "plans/f", "--replan-prompt"),
                        ("--resume", "nope", "--replan-prompt")):
            self.assertNotEqual(ask(*refused).returncode, 0, refused)


if __name__ == "__main__":
    unittest.main()
