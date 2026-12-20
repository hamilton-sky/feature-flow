"""Public retrospectives consume native progress without a driver snapshot."""

import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

from helpers import ROOT, Repo

sys.path.insert(0, str(ROOT))
from feature_flow.commands import doctor, drive, drive_result, retro, retro_events
from feature_flow.conductor import role_events
from unittest.mock import patch
from feature_flow.infra import state


class NativeRetrospective(unittest.TestCase):
    def setUp(self):
        self.repo = Repo(tickets=(("01-a", "A", "—"),))
        self.addCleanup(self.repo.close)
        self.folder = self.repo.dir / state.STATE_DIR

    def retro(self, *flags, fmt="json"):
        return subprocess.run([sys.executable, "-m", "feature_flow", "retro", "f", "--format", fmt, *flags],
                              cwd=self.repo.dir, env={**os.environ, "PYTHONPATH": str(ROOT)},
                              text=True, capture_output=True)

    def test_completed_native_run_and_external_roles_have_distinct_evidence(self):
        for name in ("agents", "guides"):
            shutil.copytree(ROOT / name, self.repo.dir / name)
        self.repo.commit("local prompt material")
        self.assertTrue(self.repo.flow("next")[1].startswith("BUILD "))
        for _ in range(2):
            self.assertTrue(self.repo.flow("prompt", "file")[1].startswith("PROMPT-FILE "))
        self.repo.resolve("plans/f/tasks/01-a.md")
        self.assertTrue(self.repo.flow("next")[1].startswith("REVIEW "))
        self.assertTrue(self.repo.flow("prompt", "file")[1].startswith("PROMPT-FILE "))
        reply = self.folder / "test-review-reply.txt"
        reply.write_text("private project prompt token=very-secret\nREVIEW: FAIL\n")
        self.assertEqual(self.repo.flow("verdict", str(reply))[0], 0)
        draft = self.retro("--strict")
        self.assertEqual(draft.returncode, 2)
        observed = json.loads(draft.stdout)
        self.assertEqual(observed["review_failures"], 1)
        self.assertEqual(observed["gate_failures"], 0)
        self.assertEqual(observed["external_assignments"], 2)
        self.assertEqual(observed["external_returns"], 2)
        self.assertNotIn("agent_calls", observed)
        reply.write_text("REVIEW: PASS\n")
        # The failed assignment must be consumed before another review can pass.
        code, line = self.repo.flow("verdict", str(reply))
        self.assertNotEqual(code, 0)
        self.assertIn("already recorded", line)
        self.assertTrue(self.repo.flow("next")[1].startswith("BUILD "))
        self.repo.path("work-01-a.txt").write_text("repaired work\n", encoding="utf-8")
        self.repo.set_status("plans/f/tasks/01-a.md", "resolved")
        self.repo.commit("fix: address the failed review")
        self.assertTrue(self.repo.flow("next")[1].startswith("REVIEW "))
        for _ in range(2):
            self.assertEqual(self.repo.flow("verdict", str(reply))[0], 0)
            code, line = self.repo.flow("next")
            self.assertEqual(code, 0)
        self.assertTrue(line.startswith("DONE "))
        self.assertFalse(drive_result.path(self.folder, "f").exists())
        checked = self.retro("--strict")
        self.assertEqual(checked.returncode, 0, checked.stderr)
        final = json.loads(checked.stdout)
        self.assertEqual(final["status"], "completed")
        self.assertEqual(final["revision"], self.repo.head())
        self.assertTrue(final["feature_accepted"])
        self.assertEqual(final["review_failures"], 1)
        for output in (checked.stdout, self.retro(fmt="markdown").stdout):
            self.assertNotIn("very-secret", output)
            self.assertNotIn("private project prompt", output)
        self.repo.path("work-01-a.txt").write_text("dirty interruption after verified revision")
        self.assertEqual(self.retro("--strict").returncode, 2)

    def test_scout_prompt_and_consumed_reply_are_separate_from_the_builder_assignment(self):
        for name in ("agents", "guides"):
            shutil.copytree(ROOT / name, self.repo.dir / name)
        self.repo.commit("local prompt material")
        self.assertTrue(self.repo.flow("next")[1].startswith("BUILD "))
        code, listing = self.repo.flow("scouts", FLOW_SCOUTS="normal")
        self.assertEqual(code, 0, listing)
        self.assertEqual(len(listing.splitlines()), 1)
        _, number, _, path = listing.split(" ", 3)
        for _ in range(2):
            self.assertEqual(self.repo.flow("scout-prompt", number, FLOW_SCOUTS="normal")[0], 0)
        Path(path).write_text("## Findings\n- private-scout-content\n")
        for _ in range(2):
            code, prompt = self.repo.flow("prompt", FLOW_SCOUTS="normal")
            self.assertEqual(code, 0, prompt)
            self.assertIn("private-scout-content", prompt)
        output = self.retro().stdout
        report = json.loads(output)
        self.assertEqual(report["external_assignments"], 2)
        self.assertEqual(report["external_returns"], 1)
        self.assertEqual(report["external_scout_assignments"], 1)
        self.assertEqual(report["external_scout_returns"], 1)
        self.assertNotIn("private-scout-content", output)

    def test_live_wait_is_distinct_from_owner_policy_stop(self):
        flags = {"FLOW_LANES": "2", "FLOW_MODE": "feature"}
        code, line = self.repo.flow("start", **flags)
        self.assertEqual(code, 0)
        flags["FLOW_SESSION"] = line.split()[-1]
        self.assertTrue(self.repo.flow("next", **flags)[1].startswith("BUILD "))
        code, line = self.repo.flow("next", **flags)
        self.assertEqual(code, 0)
        self.assertTrue(line.startswith("WAIT "))
        self.assertEqual(drive.wake_for(line, "f")[0], "waiting")
        self.assertEqual(drive_result.exit_code("waiting"), 18)
        report = json.loads(self.retro("--strict").stdout)
        self.assertEqual(report["status"], "waiting")
        self.assertEqual(report["stops"], 0)
        flags.pop("FLOW_SESSION")
        code, line = self.repo.flow("next", **flags)
        self.assertEqual(code, 1)
        self.assertTrue(line.startswith("STOP "))
        report = json.loads(self.retro("--strict").stdout)
        self.assertEqual(report["status"], "blocked")
        self.assertEqual(report["stops"], 1)

    def test_pair_assignments_distinguish_four_story_repairs_with_an_unchanged_baseline(self):
        values = {"phase": "final", "num": "all", "story_review": "example-story strict"}
        log = []
        workspace = SimpleNamespace(all=values, get=lambda name: values.get(name, ""), num=lambda name: 1, lane=0,
                                    phase_key=lambda: "final:same-base:0:1",
                                    log=lambda event: log.append((None, "all", *event.split(" ", 1))))
        with patch.dict(os.environ, {"FLOW_ROLE_DISPATCH": "external"}):
            for round_number in range(4):
                values["story_round.example-story"] = str(round_number)
                values["review_sha"] = str(round_number).zfill(40)
                role_events.assigned(workspace, 2)
                role_events.assigned(workspace, 2)
                for part in (0, 1):
                    role_events.returned(workspace, part=part)
        metrics = retro_events.metrics(log, ())
        self.assertEqual(metrics["external_assignments"], 8)
        self.assertEqual(metrics["external_returns"], 8)
        self.assertEqual(metrics["external_retries"], 0)

    def test_initial_review_does_not_inherit_a_build_retry(self):
        values = {"phase": "review", "attempt": 2, "review_attempt": 1}
        log = []
        workspace = SimpleNamespace(all=values, get=lambda name: values.get(name, ""),
                                    num=lambda name: int(values.get(name, 0)), lane=0,
                                    phase_key=lambda: "review:%s" % values["review_attempt"],
                                    log=lambda event: log.append((None, "01", *event.split(" ", 1))))
        with patch.dict(os.environ, {"FLOW_ROLE_DISPATCH": "external"}):
            role_events.assigned(workspace, 1)
            values["review_attempt"] = 2
            role_events.assigned(workspace, 1)
        metrics = retro_events.metrics(log, ())
        self.assertEqual(metrics["external_assignments"], 2)
        self.assertEqual(metrics["external_retries"], 1)

    def test_exhausted_story_counts_the_terminal_verdict_and_requires_a_decision(self):
        state.state_dir(self.repo.dir)
        log = state.log_path(self.folder, "f")
        for _ in range(3):
            state.log(log, "all", "VERDICT-FAIL")
            state.log(log, "all", "STORY-FAIL example-story")
        state.log(log, "all", "VERDICT-FAIL")
        stop = "the checkpoint of f still fails after 3 round(s): story review of example-story. the user decides what happens next"
        state.log(log, "all", "STOP " + stop)
        state.log(log, "all", "STOP " + stop)
        report = json.loads(self.retro("--strict").stdout)
        self.assertEqual(report["terminal_reason"], "story_review_limit")
        self.assertEqual(report["affected_story"], "example-story")
        self.assertEqual(report["review_failures"], 4)
        self.assertEqual(report["stops"], 1)
        self.assertEqual(report["stories"]["example-story"]["review_failures"], 4)
        self.assertEqual(report["review_round_limit"], 3)
        self.assertTrue(report["operator_decision_required"])
        self.assertFalse(report["feature_accepted"])
        run_summary = retro.drive_summary(self.repo.dir, "f", {"reason": "stop", "text": stop})
        self.assertEqual(run_summary["review_failures"], 4)
        self.assertEqual(run_summary["affected_story"], "example-story")
        with patch.object(doctor, "trust_check", return_value=("unknown", "no digest")):
            rows = dict(doctor.diagnose("f", self.repo.dir))
        self.assertIn("example-story has 4 negative verdict(s)", rows["story review"])
        self.assertIn("operator decision", rows["next"])

    def test_no_evidence_is_opt_in_failure_and_duplicate_resumes_preserve_counts(self):
        self.assertEqual(self.retro().returncode, 0)
        self.assertEqual(self.retro("--strict").returncode, 2)
        state.state_dir(self.repo.dir)
        log = state.log_path(self.folder, "f")
        assignment = "a" * 64
        log.write_text("2026-01-01T00:00:00Z,01,BUILD\n"
                       f"2026-01-01T00:01:00Z,01,ROLE-ASSIGNED {assignment} initial\n"
                       "2026-01-01T00:02:00Z,01,WAIT\n")
        baseline = json.loads(self.retro("--strict").stdout)
        with log.open("a") as stream:
            stream.write(f"2026-01-01T00:10:00Z,01,ROLE-ASSIGNED {assignment} initial\n"
                         "2026-01-01T00:11:00Z,01,RESUME\n"
                         "2026-01-01T00:12:00Z,01,WAIT\n")
        resumed = json.loads(self.retro("--strict").stdout)
        for key in ("duration_seconds", "builds", "external_assignments", "external_returns"):
            self.assertEqual(baseline[key], resumed[key])
        self.assertEqual(resumed["status"], "waiting")
