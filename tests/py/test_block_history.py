"""Public replay of actual runner output across a repair and a process restart."""
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from helpers import ROOT


class ConsultationHistory(unittest.TestCase):
    def test_manifest_checked_history_omits_private_state_fields(self):
        sys.path.insert(0, str(ROOT))
        self.addCleanup(sys.path.remove, str(ROOT))
        from feature_flow.plan.block_history import consultations

        with tempfile.TemporaryDirectory() as directory:
            top = Path(directory)
            self.assertEqual(consultations(top, "f")["status"], "unavailable")
            path = top / ".feature-flow/state/flow-f.state"
            path.parent.mkdir(parents=True)
            entry = {"id": 1, "from": "review", "role": "tester", "lane": 0,
                     "ticket": "01", "question": "Which fixture?", "why": "See the spec",
                     "answer": "The empty export", "checkout": "a" * 40, "status": "advised"}
            path.write_text("owner=private-owner-token\nconsultations=" + json.dumps([entry]) + "\n",
                            encoding="utf-8")
            self.assertEqual(consultations(top, "f")["status"], "unknown")
            manifest = {path.relative_to(top).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()}
            path.with_suffix(".trust").write_text(json.dumps(manifest), encoding="utf-8")
            result = consultations(top, "f")
            self.assertEqual(result["entries"], [entry])
            self.assertNotIn("private-owner-token", json.dumps(result))
            path.write_bytes(path.read_bytes().replace(b"empty export", b"invalid proof"))
            self.assertEqual(consultations(top, "f")["entries"], [])
            with self.assertRaises(ValueError):
                consultations(top, "../f")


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
