"""Retrospectives on successful and interrupted runs, including older CI artifacts."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import helpers

sys.path.insert(0, str(helpers.ROOT))
from feature_flow.commands import drive_result, retro
from feature_flow.infra import state


class Retrospective(unittest.TestCase):
    def setUp(self):
        repo = tempfile.TemporaryDirectory()
        self.addCleanup(repo.cleanup)
        self.top = Path(repo.name)
        self.folder = state.state_dir(self.top)
        self.path = self.folder / "reports" / "f.json"

    def cli(self, *args):
        out = StringIO()
        with patch.object(Path, "cwd", return_value=self.top), redirect_stdout(out), redirect_stderr(StringIO()):
            self.assertEqual(retro.main(args), 0)
        return out.getvalue()

    def test_direct_reports_are_sanitized_and_deterministic(self):
        result = {"status": "completed", "route": "quick", "requested_route": "auto",
                  "verification": {"passed": 3, "output": "SECRET", "failed": 0},
                  "consultations": [{"role": "designer", "text": "SECRET"}, "SECRET", "designer"],
                  "token": "SECRET", "repair_attempts": 2, "duration_seconds": 7}
        retro.record(self.top, "f", result)
        self.assertNotIn("SECRET", self.path.read_text(encoding="utf-8"))
        data = json.loads(self.cli("--format", "json"))
        self.assertEqual(data["consultations"], {"designer": 2})
        self.assertEqual(data["verification"], {"passed": 3, "failed": 0})
        self.assertEqual(data["duration_seconds"], 7)
        self.assertEqual(data["route"], "quick")
        self.assertIn("repeated failures", self.cli("f"))
        self.assertIn("| Route | quick |", self.cli("f", "--format", "markdown"))
        self.assertEqual(json.loads(self.path.read_text(encoding="utf-8")), data)

    def test_wake_has_metrics_without_eval_and_old_results_still_work(self):
        rows = ["MODE-SMALL", "BUILD", "GATE-FAIL", "GATE-TIME Test=350", "ASK-PO-USER",
                "ASK-ARCHITECT-GIVEN", "MODE-ESCALATE", "REVIEW", "GATE-FAIL", "GUARD-FAIL"]
        state.log_path(self.folder, "f").write_text("".join(
            "2026-01-01T00:0%d:00Z,01,%s\n" % (i, row) for i, row in enumerate(rows)), encoding="utf-8")
        result = {"schema": 1, "feature": "f", "reason": "ask-user", "text": "SECRET",
                  "tickets": [{"status": "resolved"}, {"status": "open"}]}
        drive_result.write(self.folder, "f", result)
        data = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(data["status"], "clarification_required")
        self.assertEqual(data["route"], "small")
        self.assertEqual(data["duration_seconds"], 540)
        self.assertEqual(data["quality_guard_failures"], 1)
        self.assertEqual(data["gate_seconds"], 350)
        self.assertEqual(data["reviews"], 1)
        self.assertEqual(data["gate_failures"], 2)
        self.assertEqual(data["escalations"], 1)
        self.assertEqual(data["resolved"], 1)
        self.assertEqual(data["consultations"], {"po": 1, "architect": 1})
        self.path.unlink()
        self.assertEqual(data, json.loads(self.cli("f", "--format", "json")))
        self.assertNotIn("SECRET", self.cli("f", "--format", "markdown"))

    def test_missing_or_malformed_data_never_claims_success(self):
        self.assertIsNone(json.loads(self.cli("f", "--format", "json")))
        self.path.parent.mkdir()
        self.path.write_text("{", encoding="utf-8")
        self.assertEqual(self.cli("f"), "")

    def test_unwritable_report_does_not_break_drive(self):
        self.path.parent.write_text("occupied", encoding="utf-8")
        with redirect_stderr(StringIO()):
            drive_result.write(self.folder, "f", {"reason": "done"})
        self.assertTrue(drive_result.path(self.folder, "f").is_file())
        self.assertEqual(self.path.parent.read_text(encoding="utf-8"), "occupied")

    def test_unknown_fields_cannot_inject_summary_content(self):
        data = retro.summary("<div>", {"status": "SECRET", "route": "SECRET",
                                      "consultations": {"architect": "SECRET"}, "recommendations": ["SECRET"]})
        text = retro.render(data, "markdown")
        self.assertNotIn("SECRET", text)
        self.assertNotIn("<div>", text)
        self.assertIn("unknown", text)
