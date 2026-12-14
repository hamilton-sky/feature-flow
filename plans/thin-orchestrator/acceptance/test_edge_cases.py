"""The edge cases table of spec.md: usage errors, a STOP, an agent CLI that is missing, a killed run, links."""

import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

import mcp_support
from fixture import Fixture, HANDOFF, ROOT, TRUST_RE, brief, wake_lines


class UsageErrors(unittest.TestCase):
    def setUp(self):
        self.fx = Fixture(self)
        self.fx.start()
        self.log = self.fx.repo.path(".feature-flow/state/flow-f.log")
        self.before = self.log.read_text(encoding="utf-8")

    def assert_usage_error(self, done, naming):
        self.assertEqual(done.returncode, 2, brief(done))
        self.assertNotIn("unknown command", done.stderr[:120], "drive is not a command yet")
        for word in naming:
            self.assertIn(word, done.stderr, brief(done))
        self.assertEqual(wake_lines(done.stdout), [], brief(done))
        self.assertEqual(self.log.read_text(encoding="utf-8"), self.before, "a conductor call was made")

    # | `FLOW_SESSION` or `FLOW_TRUST` is missing | exit 2 with a usage line; no conductor call |
    def test_a_missing_flow_session_exits_2_with_no_wake_and_no_conductor_call(self):
        self.assert_usage_error(self.fx.drive("--launcher", self.fx.fake(), remove=("FLOW_SESSION",)), ["FLOW_SESSION"])

    def test_a_missing_flow_trust_exits_2_with_no_wake_and_no_conductor_call(self):
        self.assert_usage_error(self.fx.drive("--launcher", self.fx.fake(), remove=("FLOW_TRUST",)), ["FLOW_TRUST"])

    # | `drive` started through `flow-trust.py` (`FLOW_TRUSTED=1`) | exit 2: `drive` calls `flow-trust.py` itself |
    def test_flow_trusted_exits_2(self):
        self.assert_usage_error(self.fx.drive("--launcher", self.fx.fake(), FLOW_TRUSTED="1"), ["flow-trust.py"])

    # exit 2 on a bad `--launcher`
    def test_a_bad_launcher_option_exits_2_naming_it(self):
        self.assert_usage_error(self.fx.drive("--launcher", "bogus-launcher"), ["bogus-launcher"])

    # | `FLOW_MODELS` names an unknown role or has no `=` | exit 2 naming the bad part |
    def test_flow_models_with_an_unknown_role_exits_2_naming_it(self):
        self.assert_usage_error(self.fx.drive("--launcher", self.fx.fake(), FLOW_MODELS="bogusrole=opus"), ["bogusrole"])

    def test_flow_models_without_an_equals_sign_exits_2_naming_the_part(self):
        self.assert_usage_error(self.fx.drive("--launcher", self.fx.fake(), FLOW_MODELS="reviewer"), ["reviewer"])

    # | `FLOW_PROGRESS` is not a whole number | exit 2 naming it |
    def test_flow_progress_that_is_not_a_whole_number_exits_2_naming_it(self):
        self.assert_usage_error(self.fx.drive("--launcher", self.fx.fake(), FLOW_PROGRESS="abc"), ["abc"])

    # exit 2 when not at the top of a git repo
    def test_drive_outside_the_top_of_a_git_repo_exits_2(self):
        env = self.fx.env(FLOW_TRUST=self.fx.digest, FLOW_SESSION=self.fx.token)
        sub = self.fx.repo.path("plans")
        done = subprocess.run([sys.executable, "-m", "feature_flow", "drive", "f", "--launcher", self.fx.fake()],
                              cwd=str(sub), env=dict(env, PYTHONPATH=str(self.fx.repo.dir)), stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True, timeout=120)
        self.assertEqual(done.returncode, 2, brief(done))
        self.assertNotIn("unknown command", done.stderr[:120])
        self.assertEqual(wake_lines(done.stdout), [])

    # `feature-flow --help` lists the command.
    def test_help_lists_the_drive_command(self):
        done = subprocess.run([sys.executable, "-m", "feature_flow", "--help"], cwd=str(self.fx.repo.dir),
                              env=self.fx.env(), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True, timeout=60)
        self.assertIn("feature-flow drive", done.stdout + done.stderr)


class Wakes(unittest.TestCase):
    # | The launcher cannot start (`claude` or `codex` not found) | `WAKE launcher` naming the command |
    def test_a_missing_agent_cli_wakes_launcher_naming_the_command(self):
        fx = Fixture(self)
        fx.start()
        git = subprocess.run(["which", "git"], stdout=subprocess.PIPE, universal_newlines=True).stdout.strip()
        bare = Path(tempfile.mkdtemp(prefix="bare-path-"))
        self.addCleanup(__import__("shutil").rmtree, str(bare), True)
        os.symlink(git, str(bare / "git"))
        done = fx.drive("--launcher", "claude", PATH=str(bare), FLOW_PROGRESS="0")
        self.assertEqual(done.returncode, 0, brief(done))
        wakes = wake_lines(done.stdout)
        self.assertEqual(len(wakes), 1, brief(done))
        self.assertTrue(wakes[0].startswith("WAKE launcher: "), wakes)
        self.assertIn("claude", wakes[0])

    # | `flow-trust.py` prints `STOP` first, or no `TRUST` line | `WAKE stop` with its text |
    def test_a_flow_file_edited_by_the_builder_wakes_stop_naming_the_file(self):
        fx = Fixture(self, {"builder_tamper": True})
        fx.start()
        done = fx.drive("--launcher", fx.fake(), FLOW_PROGRESS="0")
        self.assertEqual(done.returncode, 0, brief(done))
        wakes = wake_lines(done.stdout)
        self.assertEqual(len(wakes), 1, brief(done))
        self.assertTrue(wakes[0].startswith("WAKE stop: "), wakes)
        self.assertIn(".feature-flow/guides/build.md", wakes[0])
        self.assertTrue(fx.repo.path(HANDOFF).is_file())
        lines = done.stdout.rstrip("\n").splitlines()
        self.assertNotRegex(lines[-2], r"^TRUST ", "no TRUST line after a STOP the runner printed first")

    @staticmethod
    def builder_called(fx):
        try:
            return any(c.get("agent") == "ticket-builder" for c in fx.calls())
        except ValueError:
            return False

    # | `drive` killed mid-run | the handoff file's resume line already holds the latest digest |
    def test_a_killed_drive_leaves_a_resume_line_with_a_digest_the_conductor_trusts(self):
        fx = Fixture(self, {"builder_sleep": 40})
        fx.start()
        env = fx.env(FLOW_TRUST=fx.digest, FLOW_SESSION=fx.token, FLOW_PROGRESS="0")
        proc = subprocess.Popen([sys.executable, "-m", "feature_flow", "drive", "f", "--launcher", fx.fake()],
                                cwd=str(fx.repo.dir), env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                universal_newlines=True, start_new_session=True)
        try:
            deadline = time.time() + 90
            while time.time() < deadline and not self.builder_called(fx):
                if proc.poll() is not None:
                    break
                time.sleep(0.3)
            self.assertIsNone(proc.poll(), "drive ended early, exit %s" % proc.poll())
            self.assertTrue(self.builder_called(fx), "the builder was never called")
        finally:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.communicate()
        text = fx.read(HANDOFF)
        match = re.search(r"^FLOW_TRUST=([0-9a-f]{16}\.[0-9a-f]{16}) FLOW_SESSION=(\S+) feature-flow drive f$", text, re.M)
        self.assertIsNotNone(match, text)
        self.assertEqual(match.group(2), fx.token)
        fx.digest = match.group(1)
        self.assertTrue(fx.conductor("next"), "the conductor did not trust the digest in the resume line")


@unittest.skipUnless(mcp_support.HAS_MCP, "install the mcp extra")
class StatusFiles(unittest.TestCase):
    """| The progress log or the handoff file is a symlink, not a regular file, or unreadable | treated as missing |"""

    def setUp(self):
        scratch = tempfile.TemporaryDirectory(prefix="drive-status-links-")
        self.addCleanup(scratch.cleanup)
        self.repo = Path(scratch.name) / "repo"
        self.repo.mkdir()
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True, timeout=30)
        self.state = self.repo / ".feature-flow" / "state"
        self.state.mkdir(parents=True)
        self.elsewhere = Path(scratch.name) / "elsewhere"
        self.elsewhere.mkdir()

    def status(self, feature="f"):
        return mcp_support.call(self.repo, "drive_status", {"feature": feature})

    def test_symlinked_files_are_treated_as_missing(self):
        (self.elsewhere / "log").write_text("2026-12-13T10:00:00Z PROGRESS f ticket 01 build 0 min\n"
                                            "2026-12-13T10:01:00Z WAKE done: x\n", encoding="utf-8")
        (self.elsewhere / "handoff").write_text("# Handoff: f\n\nUpdated: 2026-12-13T10:01:00Z\n\n## Last wake\n\nWAKE done: x\n",
                                                encoding="utf-8")
        os.symlink(str(self.elsewhere / "log"), str(self.state / "progress-f.log"))
        os.symlink(str(self.elsewhere / "handoff"), str(self.state / "handoff-f.md"))
        result = self.status()
        self.assertFalse(result.isError, result.content)
        self.assertEqual(result.structuredContent["progress"], [])
        self.assertIsNone(result.structuredContent["wake"])
        self.assertIsNone(result.structuredContent["handoff"])

    def test_a_folder_in_place_of_the_log_is_treated_as_missing(self):
        (self.state / "progress-f.log").mkdir()
        result = self.status()
        self.assertFalse(result.isError, result.content)
        self.assertEqual(result.structuredContent["progress"], [])
        self.assertIsNone(result.structuredContent["wake"])


if __name__ == "__main__":
    unittest.main()
