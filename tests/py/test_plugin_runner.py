"""A Claude Code plugin-only setup: the repo has no install of its own and the personal home has no runner, while
the `skywrights` CLI and the plugin's files (this checkout) are there. A preview that works must not lead to an
approved build that cannot find its runner."""

import json
import shutil
import subprocess
import sys
import unittest

import helpers
from test_drive import Fixture, T1, T2


class PluginOnly(unittest.TestCase):
    def run_run(self, fx, *args):
        env = fx.env(PYTHONPATH=str(helpers.ROOT))
        done = subprocess.run([sys.executable, "-m", "skywrights", "run", "--launcher", fx.fake(), *args],
                              env=env, cwd=fx.repo.dir, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                              timeout=300)
        result = json.loads(done.stdout)
        self.assertEqual(result["exit_code"], done.returncode, done.stdout + done.stderr)
        return result

    def test_an_approved_build_finds_the_runner_the_preview_used(self):
        # Promise: with the plugin as the only install, a plan that previews also builds.
        fx = Fixture(self)
        for folder in ("scripts", "skywrights"):
            shutil.rmtree(str(fx.repo.path(folder)))
        fx.repo.commit("no repo install: the plugin is the only one")
        self.assertFalse(fx.repo.path("scripts").exists())
        preview = self.run_run(fx, "--plan", "plans/f", "--dry-run")
        self.assertEqual(preview["exit_code"], 0, preview)
        done = self.run_run(fx, "--plan", "plans/f", "--approve", preview["approval_digest"])
        self.assertEqual((done["exit_code"], done["status"]), (0, "completed"), done)
        for ticket in (T1, T2):
            self.assertIn("Status: resolved", fx.read(ticket))


if __name__ == "__main__":
    unittest.main()
