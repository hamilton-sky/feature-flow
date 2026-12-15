"""Story 6: `drive` waits as long as the conductor's own checks may take."""

import os
import shutil
import subprocess
import sys
import unittest

from _story_case import ROOT, Repo

sys.path.insert(0, str(ROOT))


def environ(**extra):
    env = {k: v for k, v in os.environ.items() if not k.startswith("FLOW_")}
    env["PYTHONPATH"] = str(ROOT)
    env.update(extra)
    return env


class DriveWaitsForAStepInsideTheGateTimeout(unittest.TestCase):
    def print_timeout(self, **extra):
        repo = Repo()
        self.addCleanup(repo.close)
        shutil.copy(str(ROOT / "scripts" / "flow-trust.py"), str(repo.path("scripts")))
        done = subprocess.run([sys.executable, "-m", "feature_flow", "drive", "f", "--print-timeout"],
                              cwd=str(repo.dir), env=environ(FLOW_TRUST="new", FLOW_SESSION="x", **extra),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, timeout=120)
        return done

    # `feature-flow drive <feature> --print-timeout` prints `CALL-TIMEOUT <seconds>`, the per-call timeout, and
    # exits 0 without a call: `5700` by default (`(3 x 30 + 5)` minutes = 95) ...
    def test_print_timeout_prints_5700_by_default_and_exits_0(self):
        done = self.print_timeout()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(done.stdout.strip().splitlines()[-1], "CALL-TIMEOUT 5700", done.stdout)

    # ... `2100` with `FLOW_GATE_TIMEOUT=10` ...
    def test_print_timeout_follows_a_gate_timeout_of_10_minutes(self):
        done = self.print_timeout(FLOW_GATE_TIMEOUT="10")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(done.stdout.strip().splitlines()[-1], "CALL-TIMEOUT 2100", done.stdout)

    # ... and `5700` with `FLOW_GATE_TIMEOUT=0` (no limit; 30 is used for the sum).
    def test_print_timeout_uses_30_when_the_gate_has_no_limit(self):
        done = self.print_timeout(FLOW_GATE_TIMEOUT="0")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(done.stdout.strip().splitlines()[-1], "CALL-TIMEOUT 5700", done.stdout)

    # The same number is `drive.call_timeout(environ)`.
    def test_call_timeout_gives_the_same_numbers(self):
        from feature_flow.commands import drive

        self.assertTrue(hasattr(drive, "call_timeout"), "feature_flow.commands.drive.call_timeout is missing")
        self.assertEqual(drive.call_timeout({}), 5700)
        self.assertEqual(drive.call_timeout({"FLOW_GATE_TIMEOUT": "10"}), 2100)
        self.assertEqual(drive.call_timeout({"FLOW_GATE_TIMEOUT": "0"}), 5700)

    # The skill tells the orchestrator to relay the latest `PROGRESS` line to the user at least every 3 minutes for
    # the whole run.
    def test_the_skill_tells_the_orchestrator_to_relay_progress_every_3_minutes(self):
        text = (ROOT / "skills" / "feature-flow" / "SKILL.md").read_text(encoding="utf-8")
        lines = [l for l in text.splitlines() if "PROGRESS" in l and "relay" in l.lower()]
        self.assertTrue(lines, "no line of the skill tells the orchestrator to relay the PROGRESS line")
        self.assertTrue(any("3 minutes" in l for l in lines), lines)


if __name__ == "__main__":
    unittest.main()
