"""doctor reports a Claude Code older than the oldest that has every flag the launcher passes to `claude -p`."""

import io
import os
import shutil
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import helpers

sys.path.insert(0, str(helpers.ROOT))
from skywrights.commands import doctor, launch


def fake_claude(folder, says):
    """A `claude` on PATH that prints `says` for --version, as a shell script and as a .cmd file."""
    program = folder / "claude"
    program.write_text("#!/bin/sh\necho '%s'\n" % says, encoding="utf-8")
    program.chmod(program.stat().st_mode | stat.S_IEXEC)
    (folder / "claude.cmd").write_text("@echo off\r\necho %s\r\n" % says, encoding="utf-8")


class ClaudeVersion(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="doctor-claude-"))
        self.addCleanup(shutil.rmtree, str(self.tmp), True)

    def on_path(self, says=None):
        if says is not None:
            fake_claude(self.tmp, says)
        return mock.patch.dict(os.environ, {"PATH": str(self.tmp)})

    def test_the_minimum_is_the_version_of_the_newest_flag_the_launcher_passes(self):
        self.assertEqual(launch.CLAUDE_MIN_VERSION, (2, 1, 259))
        argv = launch.get("claude").command("ticket-builder", "p", helpers.ROOT, self.tmp / "reply.txt")
        self.assertIn("--permission-prompts", argv)

    def test_the_version_is_read_from_claude_version(self):
        with self.on_path("2.1.200 (Claude Code)"):
            self.assertEqual(launch.claude_version(), (2, 1, 200))

    def test_no_claude_or_an_answer_without_a_version_is_none(self):
        with self.on_path():
            self.assertIsNone(launch.claude_version())
        with self.on_path("not a version"):
            self.assertIsNone(launch.claude_version())

    def test_an_older_claude_is_reported_with_the_minimum_and_how_to_update(self):
        with self.on_path("2.1.258 (Claude Code)"):
            label, text = doctor.claude_row()
        self.assertEqual(label, "claude code")
        self.assertIn("2.1.258", text)
        self.assertIn("2.1.259", text)
        self.assertIn("--permission-prompts", text)

    def test_the_minimum_and_a_newer_claude_are_not_reported(self):
        for says in ("2.1.259 (Claude Code)", "2.1.302 (Claude Code)", "3.0.0 (Claude Code)"):
            with self.on_path(says):
                self.assertIsNone(doctor.claude_row(), says)

    def test_doctor_lists_it_before_the_next_step_and_still_exits_zero(self):
        repo = helpers.Repo()
        self.addCleanup(repo.close)
        here = os.getcwd()
        os.chdir(str(repo.dir))
        self.addCleanup(os.chdir, here)
        out = io.StringIO()
        path = os.environ["PATH"]
        with mock.patch.dict(os.environ, {"PATH": str(self.tmp) + os.pathsep + path}):
            fake_claude(self.tmp, "2.0.1 (Claude Code)")
            self.assertEqual(doctor.main(["f"], out=out), 0)
        lines = out.getvalue().splitlines()
        labels = [line.split()[0] for line in lines[1:]]
        self.assertIn("claude", labels)
        self.assertLess(labels.index("claude"), labels.index("next"))

    def test_doctor_with_no_claude_prints_no_such_row(self):
        repo = helpers.Repo()
        self.addCleanup(repo.close)
        here = os.getcwd()
        os.chdir(str(repo.dir))
        self.addCleanup(os.chdir, here)
        out = io.StringIO()
        with mock.patch.object(launch, "claude_version", return_value=None):
            self.assertEqual(doctor.main(["f"], out=out), 0)
        self.assertNotIn("claude code", out.getvalue())


if __name__ == "__main__":
    unittest.main()
