"""One durable decision: an interruption between the writes of the final-decision sequence resumes to a single
consistent decision or stays blocked, and optional exports are reported without changing the verdict."""

import json
import os
import subprocess
import sys
import unittest
from unittest.mock import patch

from helpers import ROOT
sys.path.insert(0, str(ROOT))
from feature_flow.commands import delivery, delivery_report
from test_drive import Fixture, T2
import test_run_completion

SCRIPT = """
import os, sys
from pathlib import Path
from feature_flow.commands import run, drive_result
fail, trace = int(os.environ["FF_FAIL_AT"]), Path(os.environ["FF_TRACE"])
count = [0]
names = ("result-f.json", "delivery-f.json", "f.json", "outcome.json", "retro.json", "retro.md", "status.json", "report.txt")
real = drive_result.write_text
def write(path, data):
    if path.name in names and ".feature-flow" in path.parts and (count[0] or path.name == "result-f.json"):
        count[0] += 1
        with trace.open("a") as out:
            out.write("%s\\n" % path.name)
        if count[0] == fail:
            raise OSError("simulated interruption at write %d (%s)" % (count[0], path.name))
    real(path, data)
drive_result.write_text = write
sys.exit(run.main(sys.argv[1:]))
"""


class DecisionSequence(unittest.TestCase):
    invoke = test_run_completion.RunCompletion.invoke

    def fixture(self):
        fx = Fixture(self, FLOW_SCOUTS="off")
        fx.repo.path(T2).unlink()
        fx.repo.commit("one ticket")
        return fx

    def attempt(self, fx, *args, fail=0):
        trace = fx.fake_dir / "trace.txt"
        env = dict(fx.env(), FF_FAIL_AT=str(fail), FF_TRACE=str(trace))
        done = subprocess.run([sys.executable, "-B", "-c", SCRIPT, "--ci", "--launcher", fx.fake(), *args],
                              env=env, cwd=fx.repo.dir, capture_output=True, text=True, timeout=300)
        result = json.loads(done.stdout)
        self.assertEqual(result["exit_code"], done.returncode, done.stdout + done.stderr)
        names = trace.read_text().split() if trace.exists() else []
        if trace.exists():
            trace.unlink()
        return result, names

    def approve(self, fx):
        plan = ("--plan", "plans/f")
        preview = self.invoke(fx, *plan, "--dry-run")
        return (*plan, "--approve", preview["approval_digest"])

    def state(self, fx, name):
        return fx.repo.path(".feature-flow/state/" + name)

    def consistent(self, fx, outcome):
        """The saved attempt, the private result and the printed outcome tell one story."""
        saved = delivery.read(fx.repo.dir, "f")
        latest = (saved or {}).get("latest")
        raw = self.state(fx, "result-f.json")
        wake = json.loads(raw.read_text()) if raw.is_file() else {}
        if wake.get("pending_delivery"):
            self.assertFalse(wake["feature_accepted"], wake)
            self.assertNotEqual(wake["exit_code"], 0, wake)
        elif wake:
            self.assertEqual(wake["outcome"], latest["outcome"], wake)
            self.assertEqual(wake["exit_code"], latest["outcome"]["exit_code"], wake)
        if outcome["exit_code"] == 0:
            self.assertEqual(latest["outcome"], outcome["outcome"])
            self.assertTrue(outcome["feature_accepted"])
        else:
            self.assertFalse(outcome["feature_accepted"], outcome)
        return saved

    def test_interruption_before_the_decision_is_saved_resumes_to_one_decision(self):
        # write 1: the driver handoff, 2: the delivery record, 3: the published result
        for fail in (1, 2, 3):
            with self.subTest(interrupted_write=fail):
                fx = self.fixture()
                args = self.approve(fx)
                first, _ = self.attempt(fx, *args, fail=fail)
                self.assertEqual(first["exit_code"], 12, first)
                self.assertEqual(first["status"], "blocked")
                saved = self.consistent(fx, first)
                self.assertTrue(all(not a["outcome"]["delivery_accepted"] for a in (saved or {}).get("attempts", [])))
                resumed, _ = self.attempt(fx, "--resume", "f")
                self.assertEqual((resumed["status"], resumed["exit_code"]), ("completed", 0), resumed)
                saved = self.consistent(fx, resumed)
                accepted = [a for a in saved["attempts"] if a["outcome"]["delivery_accepted"]]
                self.assertEqual(len(accepted), 1, saved["attempts"])
                self.assertEqual([a["attempt"] for a in saved["attempts"]], list(range(1, len(saved["attempts"]) + 1)))
                self.assertEqual(fx.counts()["ticket-builder"], 1)
                self.assertEqual(fx.read(".feature-flow/state/flow-f.log").count(",DONE "), 1)
                self.assertEqual(resumed["agent_calls"], 0)

    def test_a_failed_corrective_record_cannot_leave_an_accepted_attempt_unannounced(self):
        # write 3 fails (publication), then the corrective delivery record (write 4) fails too
        fx = self.fixture()
        args = self.approve(fx)
        script = SCRIPT.replace("if count[0] == fail:", "if count[0] in (fail, fail + 1):")
        trace = fx.fake_dir / "trace.txt"
        env = dict(fx.env(), FF_FAIL_AT="3", FF_TRACE=str(trace))
        done = subprocess.run([sys.executable, "-B", "-c", script, "--ci", "--launcher", fx.fake(), *args], env=env,
                              cwd=fx.repo.dir, capture_output=True, text=True, timeout=300)
        first = json.loads(done.stdout)
        self.assertEqual((first["status"], first["exit_code"], done.returncode), ("blocked", 12, 12), first)
        self.assertFalse(first["feature_accepted"])
        saved = delivery.read(fx.repo.dir, "f")
        raw = json.loads(self.state(fx, "result-f.json").read_text())
        self.assertTrue(raw["pending_delivery"] and not raw["feature_accepted"], raw)
        self.assertFalse(delivery.current_success(fx.repo.dir.resolve(), "f", saved))  # nothing can consume it
        # the saved attempt and the pending handoff disagree: the delivery stays blocked, with nothing new built
        resumed, _ = self.attempt(fx, "--resume", "f")
        self.assertEqual((resumed["status"], resumed["exit_code"], resumed["terminal_reason"]),
                         ("blocked", 12, "stale_evidence"), resumed)
        self.assertFalse(resumed["feature_accepted"])
        self.assertEqual(delivery.read(fx.repo.dir, "f"), saved)
        self.assertEqual(fx.counts()["ticket-builder"], 1)

    def test_export_failures_are_their_own_field_and_never_change_the_verdict(self):
        fx = self.fixture()
        args = self.approve(fx)
        # write 10 is report.txt, the last export; the delivery is verified and stays so
        final, _ = self.attempt(fx, *args, fail=10)
        old = os.getcwd()
        os.chdir(str(fx.repo.dir))
        self.addCleanup(os.chdir, old)
        self.assertEqual((final["status"], final["exit_code"]), ("completed", 0), final)
        self.assertTrue(final["feature_accepted"])
        self.assertEqual(final["export_failures"], ["report.txt"])
        self.assertEqual(final["warnings"], ["report.txt unavailable"])
        saved = self.consistent(fx, final)
        self.assertEqual(saved["latest"]["outcome"], final["outcome"])
        self.assertFalse((fx.repo.dir / final["reports"] / "report.txt").exists())
        for name in ("outcome.json", "retro.json", "retro.md", "status.json"):
            self.assertTrue((fx.repo.dir / final["reports"] / name).is_file(), name)
        # each export in turn: the saved decision and the result are untouched, the failure is named
        for name in ("outcome.json", "retro.json", "retro.md", "status.json", "report.txt"):
            with self.subTest(export=name):
                again = json.loads(json.dumps(final))
                for key in ("warnings", "export_failures"):
                    again.pop(key, None)
                real = delivery_report.drive_result.write_text

                def write(path, text, name=name):
                    if path.name == name:
                        raise OSError("simulated")
                    real(path, text)
                with patch.object(delivery_report.drive_result, "write_text", write):
                    delivery_report.export(fx.repo.dir.resolve(), again)
                self.assertEqual(again["export_failures"], [name])
                self.assertEqual((again["status"], again["exit_code"], again["outcome"]),
                                 (final["status"], final["exit_code"], final["outcome"]))
                self.assertEqual(delivery.read(fx.repo.dir, "f")["latest"]["outcome"], final["outcome"])

    def test_stale_proof_from_an_earlier_attempt_cannot_satisfy_the_current_decision(self):
        fx = self.fixture()
        final = self.invoke(fx, *self.approve(fx))
        top = fx.repo.dir.resolve()

        def decided(**changes):
            result = dict(json.loads(json.dumps(final)), **changes)
            code = delivery.decide(top, result, 0)
            return code, result

        code, result = decided()
        self.assertEqual((code, result["outcome"]["delivery_accepted"]), (0, True), result)
        code, result = decided(delivery_id="0" * 32)  # a receipt from another delivery
        self.assertEqual((code, result["terminal_reason"], result["feature_accepted"]), (12, "stale_evidence", False))
        log = self.state(fx, "flow-f.log")
        with log.open("a") as out:  # an event after the evidence was taken
            out.write("2000-01-01T00:00:00Z,01,BUILD\n")
        code, result = decided()
        self.assertEqual((code, result["terminal_reason"], result["feature_accepted"]), (12, "stale_evidence", False))
        fx.repo.path("moved.txt").write_text("new revision")
        fx.repo.commit("move the checkout past the evidence")
        code, result = decided(event_digest=None)
        self.assertEqual((code, result["terminal_reason"], result["feature_accepted"]), (12, "stale_evidence", False))
