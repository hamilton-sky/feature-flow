"""Run the standalone integration-contract runner against `python -m feature_flow` from this checkout.

The runner (tests/contract/run_contract.py) only starts the CLI as a subprocess, so it is also the proof for
an installed wheel or a renamed executable. Here a fast subset runs in the unit suite; set
FEATURE_FLOW_CONTRACT_FULL=1 to run every scenario that needs no driver, or run the runner directly with
--cli for the driver-backed ones."""

import os
import shlex
import subprocess
import sys
import unittest

import helpers

RUNNER = helpers.ROOT / "tests" / "contract" / "run_contract.py"
FAST = ("preflight,preview-dry-run,approval-required,stale-digest,clarification-vs-approval,"
        "quick-success-publish,quick-blocked-verification,stale-receipt")


class IntegrationContract(unittest.TestCase):
    def test_public_cli_contract(self):
        command = [sys.executable, "-B", str(RUNNER), "--cli", "%s -B -m feature_flow" % shlex.quote(sys.executable),
                   "--env", "PYTHONPATH=%s" % helpers.ROOT]
        if os.environ.get("FEATURE_FLOW_CONTRACT_FULL") == "1":
            command.append("--quick")
        else:
            command += ["--only", FAST]
        done = subprocess.run(command, cwd=str(helpers.ROOT), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, universal_newlines=True, timeout=900)
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertIn("0 failed", done.stdout)


if __name__ == "__main__":
    unittest.main()
