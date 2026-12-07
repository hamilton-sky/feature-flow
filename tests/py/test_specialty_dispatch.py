"""Exercise approved specialties through the real conductor commands."""

import hashlib
import json
import shutil
import subprocess
import unittest
from pathlib import Path

from helpers import ROOT, Repo
from test_phases import ACCEPT, PASSES_WHEN_BUILT, PYTHON, T1, T2, ticket


class SpecialtyDispatch(unittest.TestCase):
    def setup(self, headers, commands="", profiles=(), *, independent=False, **env):
        self.repo = repo = Repo(tickets=())
        self.addCleanup(repo.close)
        for folder in ("agents", "guides"):
            shutil.copytree(ROOT / folder, repo.path(folder))
        repo.path("plans/f/commands.md").write_text(
            "# Commands: f\n\nSmoke: `%s -c \"pass\"`\nTest: `%s -c \"pass\"`\n" % (PYTHON, PYTHON) + commands,
            encoding="utf-8")
        registry = repo.path("plans/f/specialties.json")
        if profiles:
            registry.write_text(json.dumps({"profiles": list(profiles)}), encoding="utf-8")
        for path, fields in zip((T1, T2), headers):
            repo.path(path).write_text(ticket(path, "—" if path == T1 or independent else "01", fields), encoding="utf-8")
        repo.commit("approve plan")
        self.revision = repo.head()
        self.env = dict({"FLOW_TICKETS_PER_SESSION": "99", "FLOW_SCOUTS": "off"}, **env)
        self.env["FLOW_SESSION"] = self.command("start").split()[1]

    def command(self, *args):
        rc, out = self.repo.flow(*args, **self.env)
        self.assertEqual(rc, 0, out)
        return out

    def history(self):
        return json.loads(self.repo.state().get("specialty_handoffs", "[]"))

    def next(self, word, *args):
        line = self.command("next", *args)
        self.assertEqual(word, line.split()[0], line)
        return line

    def test_retry_uses_pinned_ticket_and_registry(self):
        self.setup([["Builder: settlement"]],
                   "Builder default: frontend\n",
                   profiles=[{"role": "builder", "profile": "settlement", "focus": ["Ledger reconciliation"]}])
        self.next("BUILD")
        first = self.command("prompt")
        self.assertIn("Specialty focus: settlement", first)
        self.assertIn("Ledger reconciliation", first)
        self.assertNotIn("Specialty focus: frontend", first)
        self.command("prompt")
        self.assertEqual(len(self.history()), 1)
        self.assertEqual(self.history()[0]["plan_revision"], self.revision)
        self.assertEqual(self.history()[0]["source"], "ticket")

        path = self.repo.path(T1)
        before = path.read_text(encoding="utf-8")
        path.write_text(before.replace("Builder: settlement", "Builder: frontend"), encoding="utf-8")
        registry = self.repo.path("plans/f/specialties.json")
        registry.write_text(registry.read_text(encoding="utf-8").replace("Ledger reconciliation", "Unsafe substitution"),
                            encoding="utf-8")
        self.next("BUILD")
        retry = self.command("prompt")
        self.assertIn("Ledger reconciliation", retry)
        self.assertNotIn("Unsafe substitution", retry)
        self.assertNotIn("Frontend builder notes", retry)
        self.assertEqual(len(self.history()), 2)

    def test_pair_review_keeps_two_prompts_and_records_the_exact_file_digests(self):
        self.setup([["Level: 2", "Reviewer: security"]], FLOW_REVIEWERS="2")
        self.next("BUILD")
        self.repo.resolve(T1)
        self.next("REVIEW")
        files = self.command("prompt", "file").splitlines()
        self.assertEqual(len(files), 2)
        self.assertEqual([row["phase"] for row in self.history()], ["review-quality", "review"])
        for line, row in zip(files, self.history()):
            path, digest = line.removeprefix("PROMPT-FILE ").rsplit(" ", 1)
            data = Path(path).read_bytes()
            self.assertIn(b"Missing authorization checks", data)
            self.assertIn(b"Do not edit any file or create a commit.", data)
            self.assertEqual(row["prompt_sha256"], digest)
            self.assertEqual(digest, hashlib.sha256(data).hexdigest())

    def test_lane_consultants_get_their_scope_without_changing_permissions(self):
        self.setup([["Level: 2", "Touches: lane/", "Tester: security"]],
                   "Architect default: backend\nDesigner default: frontend\n"
                   "PO default: accessibility\nReviewer default: api-compatibility\n",
                   FLOW_LANES="2")
        self.next("BUILD")
        lane = self.repo.path(".feature-flow/lanes/f/lane-1")
        with (lane / T1).open("a", encoding="utf-8") as handle:
            handle.write("\n## Ask: tester\n\nWhich outcome must the test assert?\n")
        subprocess.run(["git", "add", T1], cwd=lane, check=True)
        subprocess.run(["git", "commit", "-qm", "request tester advice"], cwd=lane, check=True)
        self.next("ASK", "1")
        text = self.command("prompt", "1")
        self.assertIn("Authorization outcomes", text)
        self.assertIn("Do not edit any file or create a commit.", text)
        self.assertIn("the tester owns the tests", text)
        self.assertIn(str(lane.resolve()), text)
        row, = self.history()
        self.assertEqual((row["phase"], row["lane"], row["ticket"]), ("ask-tester", 1, "01"))

    def test_tester_uses_feature_profile_and_feature_review_uses_feature_reviewer(self):
        self.setup([["Level: 1", "Tester: security", "Reviewer: security"], ["Level: 1", "Reviewer: none"]],
                   "Acceptance: `%s %s`\nTester default: accessibility\nReviewer default: backend\n"
                   % (PYTHON, ACCEPT), FLOW_FAST="1")
        self.next("TEST")
        text = self.command("prompt")
        self.assertIn("Keyboard-only journeys", text)
        self.assertIn("Apply this focus only to behavior specified in spec.md.", text)
        self.assertNotIn("Authorization outcomes", text)
        self.assertNotIn(T1, text)
        self.repo.path(ACCEPT).parent.mkdir()
        self.repo.path(ACCEPT).write_text(PASSES_WHEN_BUILT, encoding="utf-8")
        self.repo.commit("test: acceptance")
        self.next("BUILD")
        self.repo.path("feature.txt").write_text("done\n", encoding="utf-8")
        self.repo.resolve(T1)
        self.next("BUILD")
        self.repo.resolve(T2)
        self.next("REVIEW")
        text = self.command("prompt")
        self.assertIn("Concurrency and failure modes", text)
        self.assertIn("Specialty focus: security (ticket 01 only)", text)
        self.assertIn("Missing authorization checks", text)
        self.assertIn("Ticket 02 has no ticket-level specialty focus.", text)
        self.assertEqual([(row["phase"], row["ticket"], row["source"]) for row in self.history()],
                         [("test", "accept", "feature"), ("review-feature", "all", "feature"),
                          ("review-feature", "01", "ticket")])

    def test_batch_builder_keeps_specialties_scoped_to_each_ticket(self):
        self.setup([["Level: 1", "Touches: a/", "Builder: security"],
                    ["Level: 1", "Touches: b/", "Builder: accessibility"]],
                   independent=True, FLOW_FAST="1")
        self.next("BUILD")
        text = self.command("prompt")
        self.assertIn("This build is a batch of 2 small tickets", text)
        self.assertIn("Specialty focus: security (ticket 01 only)", text)
        self.assertIn("Specialty focus: accessibility (ticket 02 only)", text)
        rows = self.history()
        self.assertEqual([(row["ticket"], row["profile"]) for row in rows],
                         [("01", "security"), ("02", "accessibility")])
        self.assertEqual(len({row["prompt_sha256"] for row in rows}), 1)

    def test_legacy_builder_notes_come_from_the_approved_tree(self):
        self.setup([["Builder: frontend"]])
        self.next("BUILD")
        self.repo.path("guides/builders/frontend.md").write_text("Changed note", encoding="utf-8")
        text = self.command("prompt")
        self.assertIn("# Frontend builder notes", text)
        self.assertIn("Specialty focus: frontend", text)
        self.assertNotIn("Changed note", text)

    def test_checkpoint_review_uses_deferred_ticket_specialty(self):
        self.setup([["Level: 2", "Reviewer: security"]],
                   "Gate: end\nReviewer default: backend\n")
        self.next("BUILD")
        self.repo.resolve(T1)
        self.next("REVIEW")
        text = self.command("prompt")
        self.assertIn("The feature review guide follows.", text)
        self.assertIn("Specialty focus: backend", text)
        self.assertIn("Specialty focus: security (ticket 01 only)", text)
        self.assertEqual([(row["phase"], row["ticket"]) for row in self.history()],
                         [("review-checkpoint", "all"), ("review-checkpoint", "01")])

    def test_reset_keeps_unjudged_prompts_separate_from_a_new_attempt(self):
        self.setup([["Builder: security"]])
        self.next("BUILD")
        self.command("prompt")
        self.env["FLOW_TAKEOVER"] = "1"
        self.command("reset")
        self.env["FLOW_SESSION"] = self.command("start").split()[1]
        self.next("BUILD")
        self.command("prompt")
        old, new = self.history()
        self.assertEqual(old["outcome"]["status"], "reset")
        self.assertNotIn("outcome", new)
        self.assertNotEqual(old["handoff"], new["handoff"])
