"""Durable CI decisions, including incomplete restores and approved additions."""
import json
import subprocess
from pathlib import Path
import tempfile
import sys
import unittest
from unittest.mock import Mock, patch

import helpers
from helpers import ROOT, ticket_text, slow
sys.path.insert(0, str(ROOT))
from skywrights.commands import delivery, delivery_report
from skywrights.conductor import budget
from skywrights.conductor.errors import Stop
from test_drive import Fixture, T2
from test_drive_session import doctor
import test_run_completion


class ApprovedPolicy(unittest.TestCase):
    def test_optional_exports_fail_independently(self):
        def render(feature, out, err):
            out.write("engineering notes")
            return 0
        outcome = dict(status="completed", exit_code=0, delivery_accepted=True)
        result = dict(feature="f", delivery_id="a" * 32, attempt=1, driver_result="result-f.json", outcome=outcome.copy())
        with tempfile.TemporaryDirectory() as tmp, patch.object(delivery_report.retro, "_read", side_effect=OSError), \
                patch.object(delivery_report, "status", return_value={"approved_scope": ["01"]}), \
                patch.object(delivery_report.report, "main", side_effect=render):
            top = Path(tmp).resolve()
            delivery_report.export(top, result)
            folder = top / result["reports"]
            self.assertEqual(json.loads((folder / "outcome.json").read_text())["outcome"], outcome)
            self.assertEqual(json.loads((folder / "status.json").read_text())["approved_scope"], ["01"])
            self.assertEqual((folder / "report.txt").read_text(), "engineering notes")
            self.assertEqual(result["warnings"], ["retrospective unavailable"])

    def test_failed_binding_write_keeps_the_prior_approval(self):
        with tempfile.TemporaryDirectory() as tmp:
            top = Path(tmp).resolve()
            base = "f" * 40
            approval = dict(reviewed_revision=base, approved_scope=["01"], parent_digest=None,
                            approved_inputs="a" * 64, approved_acceptance="b" * 64, plan_digest="c" * 64,
                            obligations=dict(test_evidence="required", parked=[], whole_delivery_review=True),
                            execution_policy=dict(models={}, execution_mode="ci"))
            approval["approval_digest"] = delivery.digest(approval)
            result = dict(feature="f", execution_policy=approval["execution_policy"], execution_mode="ci")
            with patch.object(delivery.git, "is_ancestor", return_value=True):
                delivery.approve(top, result, approval, {})
                before = delivery.read(top, "f")
                write = delivery.drive_result.write_json

                def fail_layout(target, data):
                    if target.name == "layout-f.json":
                        raise OSError("failed to replace layout")
                    write(target, data)

                amended = dict(approval, parent_digest=approval["approval_digest"], approved_scope=["01", "02"])
                del amended["approval_digest"]
                amended["approval_digest"] = delivery.digest(amended)
                with patch.object(delivery.drive_result, "write_json", side_effect=fail_layout), self.assertRaises(OSError):
                    delivery.approve(top, dict(result, added_tickets=["02"]), amended, {})
                self.assertEqual(delivery.read(top, "f"), before)

    def test_budget_cannot_downgrade_review_or_reset_on_resume(self):
        conductor = Mock(all={"delivery_id": "managed"})
        conductor.num_all.side_effect = {"budget": 1, "spent": 61}.get
        for call, args in ((budget.check_budget, ()), (budget.fast_switch, ("on",)), (budget.budget_cmd, ("+5",))):
            with self.subTest(call=call.__name__), self.assertRaises(Stop):
                call(conductor, *args)
        self.assertNotIn("fast", conductor.all)
        conductor.save.assert_not_called()


class Delivery(unittest.TestCase):
    invoke = test_run_completion.RunCompletion.invoke

    def setUp(self):
        self.fx = Fixture(self, tickets_per_session="1", scouts="off")
        self.folder = self.fx.repo.path(".skywrights/state")
        self.plan = ("--plan", "plans/f")

    def start(self):
        preview = self.invoke(self.fx, *self.plan, "--dry-run")
        self.assertEqual(preview["approved_scope"], ["01", "02"])
        self.assertEqual(preview["obligations"]["test_evidence"], "required")
        first = self.invoke(self.fx, *self.plan, "--approve", preview["approval_digest"])
        self.assertEqual(first["exit_code"], 15, first)
        return first

    @slow
    def test_restore_requires_both_records_and_complete_consent(self):
        first = self.start()
        layout = self.folder / "layout-f.json"
        record = self.folder / "delivery-f.json"
        originals = {p: p.read_bytes() for p in (layout, record)}
        for missing in ([layout], [record], [layout, record], []):
            with self.subTest(missing=missing):
                for p, body in originals.items():
                    p.write_bytes(body)
                for p in missing:
                    p.unlink()
                if not missing:
                    data = json.loads(originals[record])
                    data["approvals"] = [{}]
                    record.write_text(json.dumps(data))
                self.fx.extra["SKYWRIGHTS_ON_ASK_USER"] = "po"
                self.assertNotEqual(doctor(self.fx).returncode, 0)
                r = self.invoke(self.fx, "--resume", "f")
                self.assertEqual(r["exit_code"], 12, r)
                self.assertFalse(r.get("feature_accepted"))
                self.assertEqual(self.fx.counts()["ticket-builder"], 1)
                if record in missing:
                    self.assertFalse(record.exists())
        self.assertTrue(first["delivery_id"])

    @slow
    def test_partial_attempt_history_cannot_overwrite_saved_work(self):
        first = self.start()
        record = self.folder / "delivery-f.json"
        backup = json.loads(record.read_text())
        export = self.fx.repo.path(first["reports"]) / "outcome.json"
        original = export.read_bytes()
        backup.pop("latest")
        backup["attempts"] = []
        record.write_text(json.dumps(backup))
        self.assertNotEqual(doctor(self.fx).returncode, 0)
        blocked = self.invoke(self.fx, "--resume", "f")
        self.assertEqual(blocked["exit_code"], 12)
        self.assertEqual(self.fx.counts()["ticket-builder"], 1)
        self.assertEqual(json.loads(record.read_text()), backup)
        self.assertEqual(export.read_bytes(), original)

    @slow
    def test_approved_addition_survives_resume(self):
        first = self.start()
        args = ("--resume", "f", "--amend")
        repo = self.fx.repo
        repo.path("plans/f/tasks/03-c.md").write_text(ticket_text("C", "open", "02"), encoding="utf-8")
        repo.commit("request one extra ticket")
        preview = self.invoke(self.fx, *args, "--dry-run")
        self.assertEqual(preview["status"], "preview", preview)
        self.assertEqual(preview["added_tickets"], ["03"])
        self.assertEqual(self.invoke(self.fx, *args, "--approve", first["approval_digest"])["exit_code"], 10)
        second = self.invoke(self.fx, *args, "--approve", preview["approval_digest"])
        self.assertEqual(second["exit_code"], 15, second)
        final = self.invoke(self.fx, "--resume", "f")
        self.assertTrue(final.get("feature_accepted"), final)
        self.assertEqual(first["delivery_id"], final["delivery_id"])
        self.assertEqual(first["reviewed_revision"], final["delivery_base"])
        self.assertEqual(self.fx.counts()["ticket-builder"], 3)
        self.assertEqual(sorted(final["evidence"]["tickets"]), ["01", "02", "03"])
        saved = delivery.read(repo.dir, "f")
        self.assertEqual(len(saved["approvals"]), 2)
        self.assertEqual(saved["approvals"][1]["parent_digest"], first["approval_digest"])
        wake = json.loads((self.folder / "result-f.json").read_text())
        self.assertEqual(wake["outcome"], final["outcome"])
        exports = repo.path(final["reports"])
        for name in ("outcome.json", "retro.json", "retro.md", "status.json", "report.txt"):
            self.assertTrue((exports / name).is_file(), name)
        status = json.loads((exports / "status.json").read_text())
        self.assertEqual(status["approved_scope"], ["01", "02", "03"])
        self.assertEqual(status["pending_tickets"], [])
        self.assertEqual(status["outstanding"], [])
        handoff = json.loads((repo.path(first["reports"]) / "status.json").read_text())
        self.assertEqual(handoff["ready_tickets"], ["02"])
        self.assertIn("review", handoff["outstanding"])
        self.assertEqual(status["missing_tickets"], [])
        self.assertEqual(json.loads((exports / "retro.json").read_text())["outcome"], final["outcome"])
        cmd = [sys.executable, "-m", "skywrights", "publish", "f", "--delivery-id", first["delivery_id"],
               "--revision", repo.head(), "--baseline", first["reviewed_revision"], "--attempt", str(final["attempt"]),
               "--approval", preview["approval_digest"], "--ticket", "01", "--ticket", "02", "--ticket", "03"]
        for argv, expected in ((cmd, 0), (cmd[:-2], 12), (cmd + ["--revision", first["reviewed_revision"]], 12)):
            proc = subprocess.run(argv, cwd=repo.dir, env=helpers.pack(self.fx.env()), capture_output=True, text=True, timeout=30)
            self.assertEqual(proc.returncode, expected, proc.stderr)
        result_file = self.folder / "producer.json"
        result_file.write_text(json.dumps(final))
        with_result = [*cmd, "--result", str(result_file), "--run-exit", "0"]
        proc = subprocess.run(with_result, cwd=repo.dir, env=helpers.pack(self.fx.env()), capture_output=True, text=True, timeout=30)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        snapshot = json.loads((exports / "retro.json").read_text())
        self.assertEqual(len(snapshot["attempts"]), final["attempt"])
        # The canonical receipt and compatibility view must agree on the reviewed revision.
        wake["revision"] = first["reviewed_revision"]
        (self.folder / "result-f.json").write_text(json.dumps(wake))
        for argv, expected in ((with_result, 12), ([sys.executable, "-m", "skywrights", "retro", "f",
                                                    "--format", "json", "--strict"], 2)):
            proc = subprocess.run(argv, cwd=repo.dir, env=helpers.pack(self.fx.env()), capture_output=True, text=True, timeout=30)
            self.assertEqual(proc.returncode, expected, proc.stdout + proc.stderr)
        for name in ("delivery-f.json", "result-f.json", "reports/f.json"):
            (self.folder / name).unlink()
        proc = subprocess.run([sys.executable, "-m", "skywrights", "retro", "f", "--format", "json", "--strict"],
                              cwd=repo.dir, env=helpers.pack(self.fx.env()), capture_output=True, text=True, timeout=30)
        self.assertEqual(proc.returncode, 2, proc.stdout)
        self.assertFalse(json.loads(proc.stdout).get("feature_accepted"))

    @slow
    def test_final_rejection_requires_approved_repair_and_fresh_review(self):
        repo = self.fx.repo
        repo.path(T2).unlink()
        self.fx.extra["tickets_per_session"] = "4"
        with repo.path("plans/f/commands.md").open("a") as f:
            f.write("\nGate: end\n")
        repo.commit("one checkpoint")
        self.fx.scenario(review_fails=[1])
        fake = self.fx.script.read_text()
        self.fx.script.write_text(fake.replace("prompt = sys.stdin.read()", """prompt = sys.stdin.read()
if agent == "ticket-reviewer" and prompt.startswith("Read "):
    prompt = Path(prompt[5:].split(" in full (its sha256", 1)[0]).read_text()"""))
        digest = self.invoke(self.fx, *self.plan, "--dry-run")["approval_digest"]
        failed = self.invoke(self.fx, *self.plan, "--approve", digest)
        self.assertEqual(failed["outcome"]["review"], "blocked", failed)
        self.assertEqual(failed["next_action"]["owner"], "maintainer")
        self.assertTrue((self.folder / failed["next_action"]["evidence"]).is_file())
        retry = self.invoke(self.fx, "--resume", "f")
        self.assertFalse(retry.get("feature_accepted"), retry)
        self.assertEqual(self.fx.counts()["review"], 1)
        repo.path(T2).write_text(ticket_text("Repair", "open", "01"), encoding="utf-8")
        repo.commit("propose a repair")
        args = ("--resume", "f", "--amend")
        preview = self.invoke(self.fx, *args, "--dry-run")
        self.assertEqual(len(preview["obligations"]["repair_reviews"]), 1, preview)
        final = self.invoke(self.fx, *args, "--approve", preview["approval_digest"])
        self.assertTrue(final.get("feature_accepted"), final)
        self.assertEqual(self.fx.counts()["ticket-builder"], 2)
        review = [call for call in self.fx.calls() if call["agent"] == "ticket-reviewer"][-1]
        self.assertIn("not good", review["prompt"])

    @slow
    def test_result_write_failure_cannot_publish_an_accepted_attempt(self):
        self.fx.repo.path(T2).unlink()
        self.fx.repo.commit("one ticket")
        preview = self.invoke(self.fx, *self.plan, "--dry-run")
        script = """
import sys
from skywrights.commands import run, drive_result
write = drive_result.write_json
def fail_final(path, data):
    if path.name == 'result-f.json' and data.get('feature_accepted'):
        raise OSError('simulated publication failure')
    write(path, data)
drive_result.write_json = fail_final
sys.exit(run.main(sys.argv[1:]))
"""
        cmd = [sys.executable, "-B", "-c", script, "--ci", "--launcher", self.fx.fake(),
               *self.plan, "--approve", preview["approval_digest"]]
        proc = subprocess.run(cmd, env=helpers.pack(self.fx.env()), cwd=self.fx.repo.dir, capture_output=True, text=True, timeout=240)
        self.assertEqual(proc.returncode, 12, proc.stdout + proc.stderr)
        result = json.loads(proc.stdout)
        self.assertEqual(result["outcome"]["reason"], "publication_failed", result)
        saved = delivery.read(self.fx.repo.dir, "f")
        self.assertEqual(len(saved["attempts"]), 1)
        self.assertEqual(saved["latest"]["outcome"], result["outcome"])
        self.assertFalse(result["feature_accepted"])
        self.assertEqual(json.loads((self.folder / "result-f.json").read_text())["exit_code"], 12)

    def test_preview_resolves_actual_review_and_gate_policy(self):
        self.fx.extra.update(internal="1", base_gate="on", reviewers="2",
                             review="ticket", gate_timeout="45")
        preview = self.invoke(self.fx, *self.plan, "--dry-run")
        rules = preview["obligations"]
        self.assertTrue(rules["base_gate"])
        self.assertEqual(rules["review"], "ticket")
        self.assertEqual(rules["reviewers"], 2)
        self.assertEqual(rules["gate_timeout"], 45)
        self.assertEqual(rules["tickets_per_session"], 1)

    def test_preview_binds_limits_and_reuse(self):
        before = self.invoke(self.fx, *self.plan, "--dry-run")
        for key, value in (("SKYWRIGHTS_DRIVE_MINUTES", "12"), ("gate_timeout", "120"),
                           ("gate_inputs", "[]"), ("tickets_per_session", "3")):
            with self.subTest(key=key):
                old = self.fx.extra.copy()
                self.fx.extra[key] = value
                after = self.invoke(self.fx, *self.plan, "--dry-run")
                self.assertNotEqual(before["approval_digest"], after["approval_digest"])
                self.fx.extra = old

    def test_careful_rejects_review_and_gate_downgrades(self):
        with self.fx.repo.path("plans/f/commands.md").open("a") as f:
            f.write("\nMode: careful\nAcceptance: echo ok\nAcceptance criteria: visible\n")
        self.fx.repo.commit("careful defaults")
        base = self.invoke(self.fx, *self.plan, "--dry-run")
        self.assertEqual(base["obligations"]["reviewers"], 2, base)
        self.fx.extra["internal"] = "1"
        for key, value in (("base_gate", "off"), ("fast", "1"),
                           ("gate_full", "0"), ("reviewers", "1")):
            with self.subTest(key=key):
                self.fx.extra[key] = value
                preview = self.invoke(self.fx, *self.plan, "--dry-run")
                self.assertNotIn("approval_digest", preview)
                self.assertIn("Careful", preview["reason"])
                del self.fx.extra[key]

    def test_careful_requires_acceptance(self):
        with self.fx.repo.path("plans/f/commands.md").open("a") as f:
            f.write("\nMode: careful\n")
        self.fx.repo.commit("careful")
        preview = self.invoke(self.fx, *self.plan, "--dry-run")
        self.assertIn("Acceptance", preview["reason"])
        self.assertNotIn("approval_digest", preview)

    def test_no_silent_test_command_in_ci(self):
        self.fx.repo.path(T2).unlink()
        self.fx.repo.path("t.py").write_text("# empty suite\n")
        self.fx.repo.commit("no tests")
        preview = self.invoke(self.fx, *self.plan, "--dry-run")
        final = self.invoke(self.fx, *self.plan, "--approve", preview["approval_digest"])
        self.assertNotEqual(final["exit_code"], 0)
        self.assertFalse(final.get("feature_accepted"))
