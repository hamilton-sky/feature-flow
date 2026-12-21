"""The public command and guided page agree on saved and unverifiable block progress."""

import json
import os
import subprocess
import sys
import unittest

from helpers import ROOT, Repo

sys.path.insert(0, str(ROOT))
from skywrights.infra import state
from skywrights.infra.block_evidence import KEY, digest, encode

REASON = "Check existing exports.\n```\n[Injected link](https://example.com)"
OUTPUT = "compatibility passed\n</code><script id=unexpected></script>"


class BlockProgress(unittest.TestCase):
    def setUp(self):
        self.repo = Repo(local=False)
        self.addCleanup(self.repo.close)
        self.path = self.repo.path(".skywrights/state/flow-f.state")

    def cli(self, *args):
        env = {k: v for k, v in os.environ.items() if not k.startswith("FLOW_")}
        env.update(PYTHONPATH=str(ROOT), PYTHONDONTWRITEBYTECODE="1")
        return subprocess.run(
            [sys.executable, "-m", "skywrights", *args], cwd=self.repo.dir, env=env,
            capture_output=True, text=True, timeout=20,
        )

    def progress(self):
        result = self.cli("blocks", "progress", "f")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        return json.loads(result.stdout)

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

    def test_cli_reads_the_saved_proof_and_leaves_it_unchanged(self):
        checkpoint = self.checkpoint()
        self.record({KEY: encode(checkpoint)})
        before = self.path.read_bytes()

        result = self.progress()
        self.assertEqual(result, {**checkpoint, "feature": "f", "status": "available",
                                  "conductor": [], "specialty_handoffs": [], "state_integrity": "matched_runner_manifest"})
        self.assertEqual(self.path.read_bytes(), before)

    def test_specialist_outcome_and_selection_are_bound_to_the_runner_manifest(self):
        chosen = {"ticket": "01", "role": "reviewer", "phase": "review", "lane": 0,
                  "profile": "security", "source": "ticket", "reason": "Selected in the ticket's Reviewer field.",
                  "plan_revision": "a" * 40, "handoff": "review:01", "prompt_sha256": "b" * 64,
                  "outcome": {"status": "fail", "revision": "c" * 40, "evidence": "Recorded review verdict for 01"}}
        self.record({"specialty_handoffs": json.dumps([chosen])})
        self.assertEqual(self.progress()["specialty_handoffs"], [chosen])
        self.path.write_bytes(self.path.read_bytes().replace(b"security", b"frontend"))
        self.assertEqual(self.progress()["specialty_handoffs"], [])
        self.assertEqual(self.progress()["status"], "unknown")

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
