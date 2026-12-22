"""Exercise the real pinned driver through the run interface in a disposable checkout."""

import json
import subprocess
import sys
import unittest

from helpers import slow
from test_drive import Fixture, T1, T2
from test_drive_session import doctor, fresh_machine

from skywrights.commands import drive_session


def raw(fx, *args):
    return subprocess.run([sys.executable, "-m", "skywrights", "run", "--launcher", fx.fake(), *args],
                          env=fx.env(), cwd=fx.repo.dir, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                          timeout=300)


class RunDrive(unittest.TestCase):
    def invoke(self, fx, expected, *args):
        done = raw(fx, "--non-interactive", *args)
        folder = fx.repo.path(".skywrights/state")
        if drive_session.path(folder, "f").is_file():
            secrets = drive_session.read(folder, "f")
            for key in ("trust", "session"):
                leaked = secrets[key] in done.stderr or secrets[key] in done.stdout
                self.addCleanup(self.assertFalse, leaked, key + " leaked into CI output")
        self.assertEqual(done.returncode, expected, done.stdout)
        result = json.loads(done.stdout)
        self.assertEqual(result["exit_code"], expected)
        return result

    TIERS = "lightweight=a,standard=b,smart=c"

    def refused_launcher(self, name):
        fx = Fixture(self, model_tiers=self.TIERS)
        plan = ("--plan", "plans/f", "--launcher", name)
        digest = self.invoke(fx, 0, *plan, "--dry-run")["approval_digest"]
        done = raw(fx, "--non-interactive", *plan, "--approve", digest)
        self.assertEqual(done.returncode, 12, done.stdout)
        self.assertEqual(fx.calls(), [])
        return done

    def test_a_bad_launcher_is_refused_naming_it(self):
        reason = json.loads(self.refused_launcher("bogus-launcher").stdout)["reason"]
        self.assertIn("unknown launcher 'bogus-launcher'", reason)

    def test_a_bad_launcher_diagnostic_redacts_credentials(self):
        secret = "ghp_" + "a1b2c3d4" * 3
        done = self.refused_launcher(secret)
        self.assertIn("unknown launcher", json.loads(done.stdout)["reason"])
        self.assertIn("[redacted]", done.stdout)
        self.assertNotIn(secret, done.stdout + done.stderr)

    def test_a_bad_models_setting_is_refused_naming_the_part(self):
        fx = Fixture(self, SKYWRIGHTS_MODELS="bogusrole=opus")
        result = self.invoke(fx, 12, "--plan", "plans/f", "--approve", "0" * 64)
        self.assertIn("bogusrole", result["reason"])
        self.assertEqual(fx.calls(), [])

    def test_a_shallow_clone_and_a_missing_session_are_named_by_doctor_portable(self):
        fx = Fixture(self, {"builder_asks": {"02-b.md": "user"}, "po_last": "ANSWER: USER"})
        digest = self.invoke(fx, 0, "--plan", "plans/f", "--dry-run")["approval_digest"]
        self.invoke(fx, 10, "--plan", "plans/f", "--approve", digest)
        fresh_machine(fx, depth=1)
        fx.repo.path(".skywrights/state/session-f").unlink()
        check = doctor(fx)
        self.assertEqual(check.returncode, 1, check.stdout + check.stderr)
        self.assertIn("shallow clone", check.stdout)
        self.assertIn("no session file", check.stdout)

    def test_external_assignment_is_pending_and_not_a_failed_run(self):
        fx = Fixture(self)
        plan = ("--plan", "plans/f", "--launcher", "subagent")
        digest = self.invoke(fx, 0, *plan, "--dry-run")["approval_digest"]
        result = self.invoke(fx, 17, *plan, "--approve", digest)
        self.assertEqual(result["status"], "paused")
        self.assertEqual(result["terminal_reason"], "dispatch_required")
        self.assertFalse(result["feature_accepted"])
        self.assertEqual(result["agent_calls"], 0)
        self.assertIn("spawn-f.json", result["next_action"]["evidence"])
        pending = fx.repo.path(".skywrights/state/spawn-f.json")
        original = pending.read_bytes()
        saved = pending.with_name("delivery-f.json")
        delivery_bytes = saved.read_bytes()
        args = ("--resume", "f", "--launcher", "subagent")
        for changed in (False, True):
            with self.subTest(edited=changed):
                if changed:
                    dispatch = json.loads(original)
                    dispatch["agents"][0]["reply"] = "other-reply.txt"
                    pending.write_text(json.dumps(dispatch))
                else:
                    pending.unlink()
                self.assertNotEqual(doctor(fx).returncode, 0)
                blocked = self.invoke(fx, 12, *args)
                self.assertIn("pending dispatch", blocked["reason"])
                self.assertFalse(blocked["feature_accepted"])
                self.assertEqual(blocked["terminal_reason"], "stale_evidence")
                self.assertEqual(blocked["next_action"]["owner"], "maintainer")
                self.assertEqual(blocked["next_action"]["evidence"], ".skywrights/state/delivery-f.json")
                self.assertEqual(saved.read_bytes(), delivery_bytes)
                self.assertEqual(blocked["agent_calls"], 0)
        pending.write_bytes(original)
        self.assertEqual(doctor(fx).returncode, 0)
        self.assertEqual(self.invoke(fx, 0, *args, "--dry-run")["status"], "preview")

    @slow
    def test_standalone_status_recovery(self):
        for count in (1, 2):
            with self.subTest(submissions=count):
                fx = Fixture(self, scenario={"wrong_status": count})
                plan = ("--plan", "plans/f")
                digest = self.invoke(fx, 0, *plan, "--dry-run")["approval_digest"]
                first = self.invoke(fx, 15, *plan, "--approve", digest)
                self.assertEqual(first["terminal_reason"], "ticket_status_mismatch")
                self.assertEqual(first["affected_ticket"], "01")
                self.assertFalse(first["feature_accepted"])
                self.assertIn("Expected Status: resolved", fx.read(T1))
                self.assertIn("Status: open", fx.read(T1))
                self.assertEqual(doctor(fx).returncode, 0)
                final = self.invoke(fx, 0 if count == 1 else 12, "--resume", "f")
                self.assertEqual(first["delivery_id"], final["delivery_id"])
                self.assertEqual(fx.counts()["build:01-a.md"], 2)
                self.assertEqual(final["outcome"]["delivery_accepted"], count == 1)
                if count == 2:
                    self.assertEqual(final["terminal_reason"], "ticket_status_repeated")
                    self.assertIn("Status: open", fx.read(T2))

    @slow
    def test_preview_approval_handoff_and_resume(self):
        fx = Fixture(self, tickets_per_session="1")
        with fx.repo.path("plans/f/commands.md").open("a") as handle:
            handle.write(f'\nLanes: 2\nPreflight: "{sys.executable}" -c "import os; assert not os.getenv(\'BAD_RUNNER\')"\n')
        fx.repo.commit("interactive lanes, serial driver")
        folder = fx.repo.path(".skywrights/state")
        plan = ("--plan", "plans/f")
        preview = self.invoke(fx, 0, *plan, "--dry-run")
        self.assertEqual(preview["status"], "preview")
        self.assertFalse(folder.exists())
        self.assertEqual(fx.calls(), [])
        first = self.invoke(fx, 15, *plan, "--approve", preview["approval_digest"])
        self.assertEqual(first["status"], "paused")
        self.assertEqual(first["direct_agent_calls"], 0)
        self.assertGreater(first["agent_calls"], 0)
        self.assertEqual(first["agent_calls"], first["driver_agent_calls"])
        self.assertIn("HANDOFF", drive_session.read(folder, "f"))
        self.assertIn("Status: resolved", fx.read(T1))
        self.assertIn("Status: open", fx.read(T2))
        receipt = folder / "result-f.json"
        handoff = receipt.read_bytes()
        bare = fx.drive("--from-state", "--launcher", fx.fake(), SKYWRIGHTS_UNATTENDED="1",
                        remove=("trust", "session"))
        self.assertEqual(bare.returncode, 2)
        self.assertIn("run --resume", bare.stderr)
        self.assertEqual(receipt.read_bytes(), handoff)
        wrong = subprocess.run([sys.executable, "-m", "skywrights", "run", "--resume", "f", "--dry-run"],
                               cwd=fx.repo.dir, env=fx.env(), stdin=subprocess.DEVNULL, capture_output=True, text=True)
        self.assertEqual(wrong.returncode, 12, wrong.stdout)
        self.assertIn("original execution mode", json.loads(wrong.stdout)["reason"])
        calls = fx.calls()
        fx.extra["tickets"] = "changed"
        self.assertEqual(self.invoke(fx, 12, "--resume", "f")["status"], "blocked")
        del fx.extra["tickets"]
        fx.extra["BAD_RUNNER"] = "yes"
        refused = self.invoke(fx, 12, "--resume", "f")
        self.assertEqual(refused["preflight"], "failed")
        del fx.extra["BAD_RUNNER"]
        again = self.invoke(fx, 0, "--resume", "f", "--dry-run")
        self.assertEqual(again["source"], "session")
        self.assertEqual(fx.calls(), calls)
        final = self.invoke(fx, 0, "--resume", "f")
        self.assertEqual(final["status"], "completed")
        self.assertEqual(first["delivery_id"], final["delivery_id"])
        self.assertEqual(first["approved_scope"], final["approved_scope"])
        self.assertTrue(final["outcome"]["delivery_accepted"])
        self.assertGreater(final["agent_calls"], 0)
        self.assertEqual(final["agent_calls"], len(fx.calls()) - len(calls))
        self.assertEqual(final["driver_agent_calls"], final["agent_calls"])
        report = json.loads((folder / "reports" / "f.json").read_text(encoding="utf-8"))
        self.assertEqual(report["driver_agent_calls_total"], len(fx.calls()))
        self.assertEqual(report["run_agent_calls_total"], len(fx.calls()))
        self.assertNotIn("HANDOFF", drive_session.read(folder, "f"))
        self.assertIn("Status: resolved", fx.read(T2))
        self.assertEqual(fx.counts()["ticket-builder"], 2)

    def test_supplied_plan_must_meet_the_selected_mode(self):
        fx = Fixture(self)
        config = fx.repo.path("plans/f/commands.md")
        base = config.read_text()
        plan = ("--plan", "plans/f", "--dry-run")
        fx.repo.path(T2).unlink()
        for mode, policy, expected, word in (
                ("fix", "", 12, "test-first"),
                ("careful", "Acceptance: echo ok\nAcceptance criteria: ,", 12, "criteria"),
                ("careful", "Acceptance: echo ok\nAcceptance criteria: city\nGate: end", 12, "every ticket"),
                ("explore", "", 10, "discovery")):
            with self.subTest(mode=mode, policy=policy):
                config.write_text(base + "\nMode: " + mode + "\n" + policy + "\n")
                fx.repo.commit("mode policy")
                result = self.invoke(fx, expected, *plan)
                self.assertIn(word, result["reason"])
                self.assertNotIn("approval_digest", result)
        config.write_text(base + "\nMode: feature\nSensitive: billing/\n")
        ticket = fx.repo.path(T1)
        body = ticket.read_text()
        for file in ("billing/rates.py", ".github/workflows/ci.yml"):
            ticket.write_text(body.replace("Type: task", "Type: task\nTouches: " + file))
            fx.repo.commit("protected path")
            result = self.invoke(fx, 11, *plan)
            self.assertEqual(result["next_route"], "careful")
            self.assertNotIn("approval_digest", result)
        self.assertFalse(fx.calls())

    def test_review_inaccessible_plan_stops_before_build(self):
        fx = Fixture(self)
        ticket = fx.repo.path(T1)
        original = ticket.read_text()
        hidden = original.replace("## Done when", "## Done when\n\n- Answer contains the observed gate evidence.")
        ticket.write_text(hidden)
        fx.repo.commit("approval evidence is private")
        plan = ("--plan", "plans/f")
        result = self.invoke(fx, 12, *plan, "--approve", "0" * 64)
        self.assertEqual(result["terminal_reason"], "answer_only_proof")
        self.assertEqual(result["plan_issues"][0]["ticket"], "tasks/01-a.md")
        self.assertIn("independently runnable", result["plan_issues"][0]["correction"])
        self.assertFalse(fx.repo.path(".skywrights/state/session-f").exists())
        self.assertEqual(fx.calls(), [])
        ticket.write_text(hidden.replace("Answer contains the observed gate evidence.",
                                         "The approved Test command exits 0."))
        fx.repo.commit("make proof runnable by review")
        self.assertEqual(self.invoke(fx, 0, *plan, "--dry-run")["status"], "preview")

    def test_project_command_change_invalidates_plan_approval(self):
        fx = Fixture(self)
        fx.repo.path("plans/f/commands.md").rename(fx.repo.path(".skywrights/commands.md"))
        fx.repo.commit("project commands")
        plan = ("--plan", "plans/f")
        preview = self.invoke(fx, 0, *plan, "--dry-run")
        with fx.repo.path(".skywrights/commands.md").open("a", encoding="utf-8") as out:
            out.write("\n# changed after review\n")
        fx.repo.commit("new configuration")
        stale = self.invoke(fx, 10, *plan, "--approve", preview["approval_digest"])
        self.assertEqual(stale["status"], "approval_required")
        self.assertNotEqual(stale["approval_digest"], preview["approval_digest"])
        self.assertEqual(fx.calls(), [])
        self.assertFalse(fx.repo.path(".skywrights/state/session-f").exists())

    def test_plan_authority_includes_ticket_directory_and_gate(self):
        import shutil
        fx = Fixture(self)
        plan = ("--plan", "plans/f", "--dry-run")
        shutil.copytree(fx.repo.path("plans/f/tasks"), fx.repo.path("plans/f/issues"))
        fx.repo.commit("two ticket layouts")
        original = self.invoke(fx, 0, *plan)
        fx.extra["tickets"] = "issues"
        self.assertNotEqual(original["approval_digest"], self.invoke(fx, 0, *plan)["approval_digest"])
        for path in ("../g/tasks", str(fx.repo.path("plans/f/tasks"))):
            fx.extra["tickets"] = path
            self.assertEqual(self.invoke(fx, 12, *plan)["status"], "blocked")
        fx.extra.clear()
        with fx.repo.path("plans/f/commands.md").open("a") as handle:
            handle.write("\nGate: OFF   UNSAFE\n")
        self.assertEqual(self.invoke(fx, 12, *plan)["status"], "blocked")
        self.assertEqual(fx.calls(), [])

    def test_revision_drift_invalidates_approval_before_workers(self):
        fx = Fixture(self)
        target = fx.repo.path("app.txt")
        target.write_text("v1")
        fx.repo.commit("v1")
        plan = ("--plan", "plans/f")
        preview = self.invoke(fx, 0, *plan, "--dry-run")
        target.write_text("v2")
        fx.repo.commit("v2")
        stale = self.invoke(fx, 10, *plan, "--approve", preview["approval_digest"])
        self.assertNotEqual(stale["reviewed_revision"], preview["reviewed_revision"])
        self.assertNotEqual(stale["approval_digest"], preview["approval_digest"])
        self.assertEqual(fx.calls(), [])

    def test_supplied_plan_requirement_coverage(self):
        fx = Fixture(self)
        plan = ("--plan", "plans/f", "--dry-run")
        source = "Requirement: table Exactly five columns\n"
        fx.repo.path("requirements.md").write_text(source)
        spec = fx.repo.path("plans/f/spec.md")
        original = spec.read_text() if spec.exists() else ""
        spec.write_text(original + "\n" + source.replace("five", "six"))
        config = fx.repo.path("plans/f/commands.md")
        config.write_text(config.read_text() + "\nRequirements: requirements.md\nAcceptance: echo evidence\n"
                          "Acceptance criteria: other\nAcceptance existing: table\n")
        fx.repo.commit("changed requirement")
        mismatch = self.invoke(fx, 12, *plan)
        self.assertIn("restore missing or changed requirements", mismatch["reason"])
        spec.write_text(original + "\n" + source)
        fx.repo.commit("restore the declared requirement")
        self.assertEqual(self.invoke(fx, 12, *plan)["coverage"], "failed")
        config.write_text(config.read_text().replace("other\nAcceptance existing: table", "other, table"))
        fx.repo.commit("map the new requirement")
        result = self.invoke(fx, 0, *plan)
        self.assertEqual((result["coverage"], result["requirement_count"]), ("mapped", 1))
        self.assertEqual(fx.calls(), [])
