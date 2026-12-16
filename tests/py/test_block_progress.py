"""The public command and guided page agree on saved and unverifiable block progress."""

import json
import os
import subprocess
import sys
import unittest

from helpers import ROOT, Repo

sys.path.insert(0, str(ROOT))
from feature_flow.infra import state
from feature_flow.infra.block_evidence import KEY, digest, encode

REASON = "Check existing exports.\n```\n[Injected link](https://example.com)"
OUTPUT = "compatibility passed\n</code><script id=unexpected></script>"


class BlockProgress(unittest.TestCase):
    def setUp(self):
        self.repo = Repo(local=False)
        self.addCleanup(self.repo.close)
        self.path = self.repo.path(".feature-flow/state/flow-f.state")

    def cli(self, *args):
        env = {k: v for k, v in os.environ.items() if not k.startswith("FLOW_")}
        env.update(PYTHONPATH=str(ROOT), PYTHONDONTWRITEBYTECODE="1")
        return subprocess.run(
            [sys.executable, "-m", "feature_flow", *args], cwd=self.repo.dir, env=env,
            capture_output=True, text=True, timeout=20,
        )

    def progress(self):
        result = self.cli("blocks", "progress", "f")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        return json.loads(result.stdout)

    def page(self):
        path = self.repo.path("readout.html")
        result = self.cli("brainstorm-page", "f", "--out", str(path))
        self.assertEqual(result.returncode, 0, result.stderr)
        return path.read_text(encoding="utf-8")

    def record(self, run, manifest=True):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        state.save(self.path, run)
        if manifest:
            self.path.with_suffix(".trust").write_text(
                json.dumps({self.path.relative_to(self.repo.dir).as_posix(): digest(self.path.read_bytes())}),
                encoding="utf-8",
            )

    def checkpoint(self):
        head = self.repo.head()
        proof = dict(head=head, checkout=str(self.repo.dir), exit_code=0, timed_out=False,
                     command_digest=digest(b"python check.py"), output=OUTPUT, output_truncated=False,
                     output_digest=digest(OUTPUT.encode("utf-8")), worktree_changed=False)
        attempt = dict(sequence=1, plan_revision=head, status="passed", evidence=proof,
                       **{key: proof[key] for key in ("head", "checkout", "command_digest")})
        check = dict(id="compatibility", check_id="compat", reason=REASON, ticket="01",
                     boundary="ticket", added_in=head, status="passed", evidence=proof, attempts=[attempt])
        return dict(version=1, mode="fix", path="plans/f", initial_revision=head, plan_revision=head,
                    flow_digest=digest(b"flow"), commands_digest=digest(b"commands"), spec_digest=None,
                    checks=[check], revisions=[], next_action="Continue with the next ticket.")

    def test_uses_no_build_state_for_a_legacy_or_new_run(self):
        result = self.cli("blocks", "progress", "../f")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(json.loads(result.stderr)["error"]["code"], "invalid_feature")
        self.assertEqual(self.progress()["status"], "unavailable")
        self.assertEqual(self.progress()["state_integrity"], "unavailable")
        self.assertFalse(self.path.parent.exists())

        self.record({"phase": "build", "num": "01"}, manifest=False)
        result = self.progress()
        self.assertEqual((result["status"], result["checks"], result["state_integrity"]),
                         ("unavailable", [], "unverified"))
        self.assertEqual((result["conductor"][0]["role"], result["conductor"][0]["ticket"]), ("builder", "01"))
        self.assertIn("Evidence  Unavailable", self.page())

    def test_cli_and_build_tab_use_the_same_saved_proof_and_render_literal_text(self):
        checkpoint = self.checkpoint()
        self.record({KEY: encode(checkpoint)})
        before = self.path.read_bytes()

        result = self.progress()
        self.assertEqual(result, {**checkpoint, "feature": "f", "status": "available",
                                  "conductor": [], "specialty_handoffs": [], "state_integrity": "matched_runner_manifest"})
        page = self.page()
        self.assertIn('data-step="Build"', page)
        self.assertIn('id="flow"', page)
        for text in (checkpoint["plan_revision"], "Check ID  compat", "Ticket  01", "Result  passed",
                     "Exit code  0", "Reason  Check existing exports.", "Next action  Continue with the next ticket.",
                     "compatibility passed", "&lt;/code&gt;&lt;script id=unexpected&gt;"):
            self.assertIn(text, page)
        self.assertNotIn("<script id=unexpected>", page)
        self.assertNotIn('href="https://example.com"', page)
        self.assertEqual(self.path.read_bytes(), before)

    def test_specialist_outcome_and_selection_are_bound_to_the_runner_manifest(self):
        chosen = {"ticket": "01", "role": "reviewer", "phase": "review", "lane": 0,
                  "profile": "security", "source": "ticket", "reason": "Selected in the ticket's Reviewer field.",
                  "plan_revision": "a" * 40, "handoff": "review:01", "prompt_sha256": "b" * 64,
                  "outcome": {"status": "fail", "revision": "c" * 40, "evidence": "Recorded review verdict for 01"}}
        self.record({"specialty_handoffs": json.dumps([chosen])})
        self.assertEqual(self.progress()["specialty_handoffs"], [chosen])
        self.assertIn("Specialist  reviewer / security", self.page())
        self.assertIn("Outcome  fail", self.page())
        self.path.write_bytes(self.path.read_bytes().replace(b"security", b"frontend"))
        self.assertEqual(self.progress()["specialty_handoffs"], [])
        self.assertEqual(self.progress()["status"], "unknown")

    def test_pending_block_verification_keeps_the_build_tab_current_after_tickets_close(self):
        for ticket in ("01-a", "02-b"):
            self.repo.set_status(f"plans/f/tasks/{ticket}.md", "resolved")
        checkpoint = self.checkpoint()
        checkpoint["checks"][0].update(status="pending", evidence=None, attempts=[])
        self.record({KEY: encode(checkpoint)})
        page = self.page()
        self.assertIn('class="step current" role="tabpanel" id="step-5"', page)
        self.assertIn("2 of 2 tickets done, block verification open", page)
        self.assertIn("Result  pending", page)
        self.assertNotIn("Exit code", page)

    def test_missing_or_corrupt_opt_in_evidence_keeps_the_build_tab_current(self):
        for ticket in ("01-a", "02-b"):
            self.repo.set_status(f"plans/f/tasks/{ticket}.md", "resolved")
        self.assertIn('class="step done" role="tabpanel" id="step-5"', self.page())
        self.repo.path("plans/f/flow.json").write_text("{}", encoding="utf-8")
        for want in ("unavailable", "unknown"):
            with self.subTest(want=want):
                if want == "unknown":
                    self.record({KEY: "{"})
                page = self.page()
                self.assertIn('class="step current" role="tabpanel" id="step-5"', page)
                self.assertIn("2 of 2 tickets done, block evidence " + want, page)

    def test_rejected_review_takes_priority_over_a_closed_ticket(self):
        self.repo.set_status("plans/f/tasks/01-a.md", "resolved")
        self.record({"phase": "review", "num": "01", "verdict": "fail", "review_pass": "pair",
                     "session": "private-token"})
        page = self.page()
        self.assertIn("Review failed · 01", page)
        self.assertIn("Check the findings", page)
        self.assertNotIn("private-token", page)

    def test_blocked_lane_keeps_its_own_action_visible_while_another_builds(self):
        self.record({"L1.phase": "build", "L1.num": "02", "L2.phase": "review", "L2.num": "01",
                     "L2.review_blocked": "1", "L2.verdict": "fail"})
        page = self.page()
        self.assertIn("Lane 2 reached its review limit", page)
        self.assertIn("Inspect the saved lane findings", page)
        self.assertIn("Lane 1 · Building", page)

    def test_templates_without_added_checks_explain_review_and_human_waits(self):
        checkpoint = self.checkpoint()
        checkpoint["checks"] = []
        run = {KEY: encode(checkpoint), "phase": "review", "num": "02", "review_pass": "quality",
               "owner": "never exposed", "L1.phase": "build", "L1.num": "03", "L1.block_wait_user": "1"}
        self.record(run)
        result = self.progress()
        self.assertEqual(result["checks"], [])
        self.assertEqual([(item["role"], item["status"], item["ticket"], item["lane"]) for item in result["conductor"]],
                         [("quality reviewer", "waiting_for_review", "02", None),
                          ("user", "waiting_for_human", "03", 1)])
        self.assertIn("Answer under Consulted (user)", result["next_action"])
        self.assertNotIn("never exposed", json.dumps(result))
        page = self.page()
        self.assertIn("Status  waiting for human", page)
        self.assertIn("Status  waiting for review", page)

        run.pop("L1.block_wait_user")
        run["verdict"] = "pass"
        self.record(run)
        result = self.progress()
        self.assertEqual(result["conductor"][0]["status"], "waiting_for_conductor")
        self.assertIn("process the recorded reply", result["next_action"])

    def test_missing_manifest_stale_manifest_and_corrupt_records_show_no_result(self):
        checkpoint = self.checkpoint()
        self.record({KEY: encode(checkpoint)}, manifest=False)
        self.assertEqual(self.progress()["status"], "unknown")
        self.assertEqual(self.progress()["state_integrity"], "unknown")

        self.record({KEY: encode(checkpoint)})
        state.save(self.path, {KEY: encode({**checkpoint, "next_action": "changed outside the runner"})})
        self.assertEqual(self.progress()["status"], "unknown")

        checkpoint["checks"][0]["evidence"]["output"] = "changed with a matching manifest"
        self.record({KEY: encode(checkpoint)})
        result = self.progress()
        self.assertEqual((result["status"], result["checks"]), ("unknown", []))
        page = self.page()
        self.assertIn("Evidence  Unknown", page)
        self.assertNotIn("Result  passed", page)

    @unittest.skipUnless(hasattr(os, "symlink") and os.name != "nt", "symlinks need privileges on Windows")
    def test_run_state_and_its_directory_cannot_be_redirected(self):
        self.record({"phase": "build"}, manifest=False)
        other = self.repo.path("replacement.state")
        self.path.rename(other)
        self.path.symlink_to(other)
        self.assertEqual(self.progress()["status"], "unknown")

        directory = self.path.parent
        other = self.repo.path("replacement")
        directory.rename(other)
        directory.symlink_to(other, target_is_directory=True)
        self.assertEqual(self.progress()["status"], "unknown")
