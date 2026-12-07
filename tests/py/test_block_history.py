"""Public replay of actual runner output across a repair and a process restart."""
import importlib.util
import json
import os
import subprocess
import sys
import unittest

from helpers import ROOT


@unittest.skipUnless(importlib.util.find_spec("jsonschema"), "requires the optional blocks extra")
class Replay(unittest.TestCase):
    def test_replay_records_verification_and_repair_in_order_without_running_a_check(self):
        # Reuse the same public trusted-runner harness and sample repository as phase two.
        import test_block_execution as runtime
        flow = runtime.BlockExecution()
        flow.setUp()
        self.addCleanup(flow.doCleanups)
        original = runtime.extra("compat-check", "compat")
        added = runtime.extra("boundary-check", "boundary")
        flow.write_flow(original)
        flow.start()
        self.assertIn("DONE", flow.run_flow("next"))
        flow.start()
        flow.run_flow("replan-prompt", "repair")
        flow.write_flow(original, added, commit=False)
        flow.run_flow("repair-check")
        flow.repo.commit("plan(f): approve boundary check")
        self.assertIn("DONE", flow.run_flow("next"))

        def read():
            out = subprocess.check_output(
                [sys.executable, "-m", "feature_flow", "blocks", "replay", "f"],
                cwd=flow.repo.dir, env=dict(os.environ, PYTHONPATH=str(ROOT)), text=True)
            return json.loads(out)

        saved = flow.repo.path(runtime.STATE)
        before = saved.read_bytes()
        result = read()
        self.assertEqual(result["status"], "available")
        self.assertEqual([event["kind"] for event in result["events"]], ["check", "repair", "check"])
        first, repair, last = result["events"]
        self.assertEqual([event["sequence"] for event in result["events"]], [1, 2, 3])
        self.assertEqual(first["plan_revision"], repair["old_revision"])
        self.assertEqual(last["plan_revision"], repair["new_revision"])
        self.assertIn("stdout from boundary", last["evidence"]["output"])
        self.assertEqual(read(), result)
        self.assertEqual(before, saved.read_bytes())
        self.assertEqual(flow.marks(), ["compat", "boundary"])
        saved.write_bytes(before + b"extra=tampered\n")
        corrupt = read()
        self.assertEqual((corrupt["status"], corrupt["events"]), ("unknown", []))
