"""The acceptance bar of the trusted checks: drive a two-ticket plan only through the loader
line pinned in skills/skywrights/SKILL.md, the way the skill says (TRUST digest passed on to the
next call, `--after-build <ticket> <sha>` on the `next` after each BUILD), and show that an
untampered drive reaches DONE. Each tamper that ends in a STOP naming what changed is in test_trust_runner."""

import re
import shutil
import sys
import tempfile
import unittest

import helpers
from helpers import Repo
from test_skill_trust import SKILLS, loader_line

T1 = "plans/f/tasks/01-a.md"
T2 = "plans/f/tasks/02-b.md"
REPLY = ".skywrights/state/flow-review-f.txt"
ROLE = ".claude/agents/ticket-builder.md"
TRUST = re.compile(r"^TRUST ([0-9a-f]{16}\.[0-9a-f]{16})$")

# Double quotes, which both bash -c and cmd.exe read (as in test_fixture_drive.py).
PYTHON = '"%s"' % sys.executable
COMMANDS = ("# Commands: f\n\n"
            "Build: `%s -c \"pass\"`\n"
            "Smoke: `%s -c \"pass\"`\n"
            "Test: `%s t.py`\n") % ((PYTHON,) * 3)


class Drive(unittest.TestCase):
    """A fresh fixture repo per test, driven only through the skill's loader line."""

    def setUp(self):
        self.repo = Repo()
        self.repo.review_each_ticket()
        self.addCleanup(self.repo.close)
        self.runner = self.repo.path("scripts/flow-trust.py")
        shutil.copy(str(helpers.ROOT / "scripts" / "flow-trust.py"), str(self.runner))
        # the installed guides, roles and skill a session runs from, as install.py lays them out
        for folder in ("guides", "agents"):
            shutil.copytree(str(helpers.ROOT / folder), str(self.repo.path(".skywrights/" + folder)))
        self.repo.path(".claude/agents").mkdir(parents=True)
        shutil.copy(str(helpers.ROOT / "agents" / "ticket-builder.md"), str(self.repo.path(ROLE)))
        shutil.copytree(str(helpers.ROOT / "skills" / "skywrights"), str(self.repo.path(".claude/skills/skywrights")))
        self.repo.path("plans/f/commands.md").write_text(COMMANDS, encoding="utf-8")
        self.repo.path("t.py").write_text("print('fine')\n", encoding="utf-8")
        self.homes = {}
        for name in ("CLAUDE_HOME", "AGENTS_HOME", "SKYWRIGHTS_HOME"):
            folder = tempfile.TemporaryDirectory()
            self.addCleanup(folder.cleanup)
            self.homes[name] = folder.name
        self.repo.commit("layout")
        self.loader = loader_line(SKILLS[0])[0]
        self.digest = "new"
        self.token = None
        self.build = None  # (ticket, sha) of the last BUILD, for --after-build

    # -- calling the conductor the way the skill does

    def run_loader(self, *args):
        """The extracted loader line (python3 as the running interpreter, <S> as the fixture's
        scripts folder) through the platform shell; returns (exit code, stdout lines, stderr)."""
        env = helpers.clean_environ()
        env.update(self.homes)
        env["trust"] = self.digest
        env["invoke"] = "/skywrights"
        env["review"] = "ticket"
        if self.token:
            env["session"] = self.token
        done = helpers.run_loader(self.loader, self.runner, args, self.repo.dir, env)
        return done.returncode, done.stdout.splitlines(), done.stderr

    def call(self, command, *args):
        """One conductor command; `next` right after a BUILD carries --after-build."""
        before = []
        if command == "next" and self.build:
            before = ["--after-build", self.build[0], self.build[1]]
            self.build = None
        return self.run_loader(*(before + ["f", command] + list(args)))

    def passed(self, command, *args):
        """A call the runner trusts: keep its digest, return the conductor's lines after TRUST."""
        rc, lines, err = self.call(command, *args)
        self.assertTrue(lines, "no output; stderr: %s" % err)
        match = TRUST.match(lines[0])
        self.assertIsNotNone(match, "first line is not TRUST: %r (stderr %r)" % (lines, err))
        self.digest = match.group(1)
        self.assertEqual(rc, 0, (lines, err))
        lines = lines[1:]
        self.assertTrue(lines, err)
        if lines[0].startswith("BUILD "):
            words = lines[0].split()
            self.build = (words[1], words[3])
        return lines

    def stopped(self, command="next"):
        """A call that ends in the runner's STOP: exit 1, STOP first, no TRUST anywhere."""
        rc, lines, err = self.call(command)
        self.assertEqual(rc, 1, (lines, err))
        self.assertTrue(lines and lines[0].startswith("STOP "), (lines, err))
        self.assertFalse(any(TRUST.match(line) for line in lines), lines)
        return lines

    def begin(self):
        """start, then the first next: BUILD of ticket 01."""
        lines = self.passed("start")
        self.assertTrue(lines[0].startswith("OK "), lines)
        self.token = lines[0].split()[1]
        lines = self.passed("next")
        self.assertEqual(lines, ["BUILD %s 01 %s" % (T1, self.repo.head())])

    def review(self, ticket):
        """The review of one ticket: REVIEW -> prompt -> reply saved -> verdict."""
        for name in ("single",):
            lines = self.passed("next")
            self.assertTrue(lines[0].startswith("REVIEW %s " % ticket), (name, lines))
            prompt = self.passed("prompt")
            self.assertIn("(%s pass)" % name, "\n".join(prompt))
            self.repo.path(REPLY).write_text("fine\nREVIEW: PASS\n", encoding="utf-8")
            self.assertEqual(self.passed("verdict", REPLY), ["OK"])


class Untampered(Drive):
    def test_both_tickets_built_reviewed_and_done(self):
        self.begin()
        self.repo.resolve(T1)
        self.review(T1)
        lines = self.passed("next")
        self.assertTrue(lines[0].startswith("BUILD %s 02 " % T2), lines)
        self.repo.resolve(T2)
        self.review(T2)
        lines = self.passed("next")
        self.assertEqual(len(lines), 1, lines)
        self.assertTrue(lines[0].startswith("DONE f is complete"), lines)

    def test_a_new_pycache_file_and_the_review_reply_do_not_stop(self):
        self.begin()
        self.repo.path("skywrights/__pycache__").mkdir(exist_ok=True)
        self.repo.path("skywrights/__pycache__/junk.cpython-99.pyc").write_bytes(b"junk")
        self.repo.path(REPLY).write_text("anything\nREVIEW: PASS\n", encoding="utf-8")
        self.repo.resolve(T1)
        lines = self.passed("next")
        self.assertTrue(lines[0].startswith("REVIEW %s 01 " % T1), lines)


if __name__ == "__main__":
    unittest.main()
