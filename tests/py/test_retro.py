"""Retrospectives on successful and interrupted runs, including older CI artifacts."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import helpers

sys.path.insert(0, str(helpers.ROOT))
from feature_flow.commands import doctor, drive_result, retro
from feature_flow.conductor import review_history
from feature_flow.conductor.policy import engineering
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

    def test_resume_preserves_failed_attempt_and_direct_totals(self):
        retro.record(self.top, "f", {"status": "failed", "operation": "run", "selected_route": "quick",
                                    "gate_failures": 2, "agent_calls": 2, "repair_attempts": 1,
                                    "reason": "PRIVATE"})
        retro.record(self.top, "f", {"status": "completed", "operation": "resume", "selected_route": "quick",
                                    "agent_calls": 0, "verification": {"passed": 1}})
        data = json.loads(self.cli("f", "--format", "json"))
        self.assertEqual(data["status"], "completed")
        self.assertEqual([item["operation"] for item in data["attempts"]], ["run", "resume"])
        self.assertEqual(data["attempts"][0]["terminal_reason"], "verification_failed")
        self.assertEqual(data["direct_attempt_totals"], {"agent_calls": 2, "gate_failures": 2, "repair_attempts": 1})
        self.assertNotIn("PRIVATE", self.cli("f", "--format", "markdown"))

    def test_handoff_refreshes_counts_and_requires_a_current_terminal_event(self):
        log = state.log_path(self.folder, "f")
        state.log(log, "01", "BUILD")
        drive_result.write(self.folder, "f", {"schema": 1, "feature": "f", "reason": "handoff",
                                              "tickets": [{"num": "01", "status": "open"}]})
        recorded = json.loads(drive_result.path(self.folder, "f").read_text())
        self.assertEqual(recorded["event_cutoff"], 1)
        state.log(log, "-", "RESET")
        state.log(log, "02", "BUILD")
        state.log(log, "all", "REVIEW")
        with patch.object(drive_result, "ticket_list", return_value=[{"num": "01", "status": "resolved"}] * 6):
            stale = json.loads(self.cli("f", "--format", "json"))
            self.assertEqual(stale["status"], "stale")
            self.assertIsNone(stale["feature_accepted"])
            self.assertEqual(stale["event_cutoff"], 4)
            self.assertEqual(stale["resolved"], 6)
            self.assertEqual(stale["builds"], 2)
            self.assertEqual(stale["reviews"], 1)
            state.log(log, "all", "STOP " + engineering.BLOCKED)
            blocked = json.loads(self.cli("f", "--format", "json"))
            self.assertEqual(blocked["terminal_reason"], "engineering_prerequisite")
            self.assertFalse(blocked["feature_accepted"])
            self.assertEqual(blocked["event_cutoff"], 5)
            self.assertEqual(blocked["stops"], 1)
            self.assertEqual(blocked["attempts"][0]["status"], "paused")
            state.log(log, "all", "STOP " + engineering.INVALID)
            invalid = json.loads(self.cli("f", "--format", "json"))
            self.assertEqual(invalid["terminal_reason"], "invalid_engineering_report")
            self.assertFalse(invalid["feature_accepted"])
            self.assertIn("ask or block", invalid["next_action"]["action"])

    def test_doctor_recovers_local_review_history_and_engineering_reason(self):
        ws = SimpleNamespace(state_file=state.state_path(self.folder, "f"), feature="f",
                             folder=self.top, lane=2, get=lambda key: "03", num=lambda key: 1)
        findings = "1. major: The web result needs keyboard navigation."
        with patch.dict("os.environ", {"FLOW_SESSION": "abc-private-session"}):
            review_history.save(ws, findings + " Session abc-private-session")
        latest = state.file_path(self.folder, "f", "findings")
        latest.write_text(findings)
        latest.unlink()  # reset clears the transient reviewer handoff
        decision = {"action": "block", "phase": "review", "summary": "Visibility conflict",
                    "reason": "Anonymous visibility is unspecified", "evidence": "Plan and deployed behavior differ"}
        ws.state_file.write_text(engineering.KEY + "=" + json.dumps([decision]) + "\n")
        with patch.object(doctor, "trust_check", return_value=("unknown", "no digest")), \
                patch.object(doctor.git, "changes", return_value=[]):
            output = doctor.render("f", doctor.diagnose("f", self.top))
        self.assertIn("Visibility conflict", output)
        self.assertIn("Plan and deployed behavior differ", output)
        self.assertIn("engineering has blocked this run", output)
        paths = review_history.retained(self.folder, "f")
        self.assertEqual(len(paths), 1)
        self.assertIn(paths[0].name, output)
        self.assertIn(findings, paths[0].read_text())
        self.assertNotIn("abc-private-session", paths[0].read_text())

    def test_review_block_is_retained_even_without_a_verdict(self):
        from feature_flow.conductor.errors import Stop
        from feature_flow.conductor.phases.review import record_verdict

        run = {"story_review": "web light", "story_round.web": 2, "review_sha": "reviewed"}
        ws = SimpleNamespace(state_file=state.state_path(self.folder, "f"), feature="f", folder=self.top,
                             lane=0, all=run, get=run.get, num=lambda key: run.get(key, 0))
        reply = self.folder / "reply.txt"
        reply.write_text("Blocked on inaccessible evidence", encoding="utf-8")
        with patch.object(engineering, "record", side_effect=Stop("blocked")), \
                patch.object(review_history.git, "commit_sha", return_value="a" * 40) as commit:
            with self.assertRaisesRegex(Stop, "blocked"):
                record_verdict(ws, str(reply), final=True)
        commit.assert_called_once_with("reviewed", cwd=self.top)
        saved, = review_history.retained(self.folder, "f")
        text = saved.read_text(encoding="utf-8")
        self.assertIn("Subject: story web", text)
        self.assertIn("Review round: 3", text)
        self.assertIn("Blocked on inaccessible evidence", text)

    def test_review_limit_reports_blocker_even_when_all_tickets_resolved(self):
        result = {"schema": 1, "feature": "f", "reason": "stop",
                  "text": "the feature review of f still fails after 5 round(s). PRIVATE",
                  "tickets": [{"num": f"0{i}", "status": "resolved", "title": "PRIVATE"} for i in range(1, 6)]}
        benchmark = helpers.ROOT / "docs/benchmarks/0.69.0/baatra/evidence/final-review.txt"
        (self.folder / "flow-review-f.txt").write_bytes(benchmark.read_bytes())
        drive_result.write(self.folder, "f", result)
        data = json.loads(self.cli("f", "--format", "json"))
        self.assertEqual(data["status"], "blocked")
        self.assertEqual(data["resolved"], 5)
        self.assertFalse(data["feature_accepted"])
        self.assertEqual(data["terminal_reason"], "review_limit")
        self.assertEqual(data["review_round_limit"], 5)
        self.assertEqual(data["affected_ticket"], "02")
        self.assertEqual(data["next_action"]["evidence"], ".feature-flow/state/flow-review-<feature>.txt")
        self.assertIn(".feature-flow/state/flow-review-f.txt", self.cli("f"))
        self.assertIn("review findings", data["next_action"]["action"])
        self.assertNotIn("garden-cafe", self.cli("f", "--format", "json"))
        self.assertNotIn("affected_ticket", retro.drive_summary(self.top, "f", {**result, "tickets": []}))
        self.assertNotIn("PRIVATE", self.cli("f", "--format", "json"))
        result["text"] = "02-private-title still fails the pair review after 3 round(s) at level 2"
        snapshot = retro.drive_summary(self.top, "f", result)
        self.assertEqual(snapshot["affected_ticket"], "02")
        self.assertEqual(snapshot["resolved"], 4)
        self.assertEqual(snapshot["review_round_limit"], 3)
        self.assertNotIn("private-title", json.dumps(snapshot))

    def test_driver_snapshot_includes_only_its_own_wrapper_metrics(self):
        result = {"schema": 1, "feature": "f", "reason": "done", "driver_agent_calls": 3,
                  "tickets": [{"status": status} for status in ("done", "closed", "resolved", "open")]}
        with retro.wrapper({"direct_agent_calls": 2, "requested_route": "feature", "consultations": ["po"]}):
            drive_result.write(self.folder, "f", result)
        drive_result.write(self.folder, "f", {**result, "driver_agent_calls": 1})
        data = json.loads(self.cli("f", "--format", "json"))
        first, second = data["attempts"]
        self.assertEqual(first["agent_calls"], 5)
        self.assertEqual(first["direct_agent_calls"], 2)
        self.assertEqual(first["driver_agent_calls"], 3)
        self.assertEqual(first["requested_route"], "feature")
        self.assertEqual(first["consultations"], {"po": 1})
        self.assertEqual(data["run_agent_calls_total"], 6)
        self.assertEqual(data["direct_agent_calls_total"], 2)
        self.assertEqual(data["driver_agent_calls_total"], 4)
        self.assertEqual(second["resolved"], 3)
        self.assertEqual(second["agent_calls"], 1)
        self.assertNotIn("direct_agent_calls", second)

    def test_review_evidence_keeps_placeholder_for_sanitized_feature(self):
        report = retro.summary("café export", {"status": "planning_required", "terminal_reason": "plan_review_failed"})
        self.assertIn("plan-review-<feature>.json", retro.render(report, "markdown"))
        self.assertNotIn("plan-review-caf_ export.json", retro.render(report, "terminal"))

    def test_drive_summary_tolerates_missing_and_malformed_outcomes(self):
        for result in (None, [], {}, {"reason": []}):
            with self.subTest(result=result):
                self.assertEqual(retro.drive_summary(self.top, "f", result), {})
        result = {"reason": "stop", "tickets": [None, {}], "repairs": None, "assumptions": 0, "text": ["secret"]}
        self.assertEqual(retro.drive_summary(self.top, "f", result)["terminal_reason"], "blocked")
        (self.folder / "flow-review-f.txt").write_bytes(b"\xff")
        result["text"] = "the feature review of f still fails after 5 round(s)"
        snapshot = retro.drive_summary(self.top, "f", result)
        self.assertEqual(snapshot["terminal_reason"], "review_limit")
        self.assertNotIn("affected_ticket", snapshot)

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

    def test_tester_failure_suggests_startup_fix_without_exposing_logs(self):
        wake = dict(reason="stop", text="the tester of f did not finish after 2 attempt(s): "
                     "acceptance harness timed out during application startup. PRIVATE")
        result = retro.drive_summary(self.top, "f", wake)
        self.assertEqual(result["terminal_reason"], "acceptance_startup")
        self.assertIn("acceptance-attempts", result["next_action"]["evidence"])
        self.assertNotIn("PRIVATE", json.dumps(result))
