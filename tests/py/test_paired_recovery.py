"""Exercise recovery from a truncated paired verdict through the conductor."""

import unittest
from pathlib import Path

import test_gate_note as fixtures


NEGATIVE = ('1. major - compatibility regression\n'
            'ENGINEERING: {"action":"inform","summary":"Checked compatibility","reason":"Public API"}\n'
            'STATUS: fail\nEVIDENCE: Public result shape changed\n')
PASS = "STATUS: done\nEVIDENCE: Scope reviewed\nREVIEW: PASS\n"
FAIL = NEGATIVE + "REVIEW: FAIL\n"


class PairedRecovery(unittest.TestCase):
    def setUp(self):
        self.flow = fixtures.GateNote()
        self.addCleanup(self.flow.doCleanups)
        self.flow.plan((("01-a", "A", "—", ["Level: 3"]), ("02-b", "B", "01", [])), FLOW_REVIEWERS="2")
        self.assertTrue(self.flow.to_review().endswith(" pair"))
        code, prompts = self.flow.repo.flow("prompt", "file", **self.flow.env)
        self.assertEqual(code, 0, prompts)
        self.prompts = [Path(line.split(" ", 1)[1].rsplit(" ", 1)[0])
                        for line in prompts.splitlines() if line.startswith("PROMPT-FILE ")]
        self.assertEqual(len(self.prompts), 2, prompts)
        self.replies = [path.with_suffix(".reply") for path in self.prompts]

    def submit(self, first, second, *, member=0):
        for path, body in zip(self.replies, (first, second)):
            path.write_text(body, encoding="utf-8")
        return self.flow.repo.flow("verdict", str(self.replies[member]), **self.flow.env)

    def test_advisory_on_dependent_does_not_rebuild_passing_ticket(self):
        spec = ("SPEC\n- scope: OK. I reviewed the changed files.\n"
                "- Acceptance run: target height is NOT MET for ticket 02, not for this ticket.\n")
        self.assertEqual(self.submit(PASS, spec + PASS), (0, "OK"))
        self.assertTrue(self.flow.next().startswith("BUILD " + fixtures.T2))

    def test_conflicting_status_lines_in_one_pair_member_are_not_a_pass(self):
        double = "STATUS: fail\nEVIDENCE: x\n" + PASS + "STATUS: done\n"
        code, reply = self.submit(PASS, double)
        self.assertNotEqual((code, reply), (0, "OK"))
        self.assertNotIn("VERDICT-PASS", self.flow.repo.log())

    def test_identical_status_repeats_and_fenced_examples_in_a_pair_member_still_pass(self):
        fenced = "```\nSTATUS: fail\n```\n" + PASS
        self.assertEqual(self.submit(PASS, fenced), (0, "OK"))

    def test_unknown_ticket_cannot_excuse_an_unmet_check(self):
        spec = "- Acceptance run: size NOT MET for ticket 99, not for this ticket.\n"
        self.assertEqual(self.submit(PASS, spec + PASS), (0, "OK"))
        self.assertTrue(self.flow.next().startswith("BUILD " + fixtures.T1))

    def test_scope_and_acceptance_conflicts(self):
        from feature_flow.conductor.policy.review import unmet

        for line in ("- scope: OK", "- scope: OK.", "- Scope: OK. The range is a..b."):
            self.assertFalse(unmet(line), line)
        for line in ("- scope: OK but also x", "- scope: OK. Changed files outside scope.",
                     "- scope: OK. NOT MET", "- scope: OK. Unrelated edits.", "- scope: other.py", "- scope: OKish",
                     "- test first: MISSING", "- acceptance: NOT MET for ticket 01, not for this ticket.",
                     "- Acceptance: NOT MET here. NOT MET for ticket 02, not for this ticket.",
                     "- Size: NOT MET for ticket 02, not for this ticket.", "- Acceptance: NOT MET"):
            self.assertTrue(unmet(line, pending={"02"}), line)
        self.assertTrue(unmet("- Acceptance: NOT MET for ticket 02, not for this ticket."))

    def test_negative_cannot_be_erased_on_resubmission(self):
        conflict = "1. blocker - login regression\nSTATUS: done\nEVIDENCE: cannot log in\nREVIEW: FAIL\n"
        self.assertIn("retained unresolved", self.submit(conflict, PASS)[1])
        self.assertNotEqual(self.submit(PASS, PASS)[0], 0)
        code, step = self.flow.repo.flow("next", **self.flow.env)
        self.assertEqual(code, 0, step)
        self.assertTrue(step.startswith("BUILD"), step)
        self.assertIn("login regression", self.flow.repo.path(fixtures.T1).read_text())

    def test_checklist_override(self):
        self.assertEqual(self.submit("- Login works: NOT MET\n" + PASS, PASS), (0, "OK"))
        code, step = self.flow.repo.flow("next", **self.flow.env)
        self.assertEqual(code, 0, step)
        self.assertTrue(step.startswith("BUILD"), step)

    def test_a_missing_peer_does_not_erase_a_completed_failure(self):
        self.replies[0].write_text(FAIL, encoding="utf-8")
        code, message = self.flow.repo.flow("verdict", str(self.replies[0]), **self.flow.env)
        self.assertNotEqual(code, 0)
        self.assertIn("retained unresolved", message)
        self.assertNotEqual(self.submit(PASS, PASS)[0], 0)
        code, step = self.flow.repo.flow("next", **self.flow.env)
        self.assertEqual(code, 0, step)
        self.assertTrue(step.startswith("BUILD"), step)
        self.assertIn("compatibility regression", self.flow.repo.path(fixtures.T1).read_text())

    def test_truncated_negative_requires_original_reply_with_final_line(self):
        head = self.flow.repo.head()
        code, reply = self.submit(NEGATIVE, PASS)
        self.assertEqual(code, 0, reply)
        self.assertTrue(reply.startswith("RETRY paired review reply"))
        history = self.flow.repo.path(".feature-flow/state/review-history/f")
        self.assertTrue(any("major - compatibility regression" in path.read_text(encoding="utf-8")
                            for path in history.glob("*.md")))
        self.assertEqual(self.flow.repo.head(), head)
        code, reply = self.flow.repo.flow("next", **self.flow.env)
        self.assertNotEqual(code, 0, reply)
        self.assertNotIn("DONE", reply)
        self.assertEqual(self.submit(FAIL, PASS), (0, "OK"))
        code, reply = self.flow.repo.flow("next", **self.flow.env)
        self.assertEqual(code, 0, reply)
        self.assertTrue(reply.startswith("BUILD"), reply)
        findings = self.flow.repo.path(fixtures.T1).read_text()
        self.assertIn("major - compatibility regression", findings)

    def test_passing_verdict_cannot_hide_a_major_finding_on_level_three(self):
        reply = "1. major - compatibility regression\n" + PASS
        self.assertEqual(self.submit(reply, PASS), (0, "OK"))
        code, step = self.flow.repo.flow("next", **self.flow.env)
        self.assertEqual(code, 0, step)
        self.assertTrue(step.startswith("BUILD"), step)
        self.assertIn("major - compatibility regression", self.flow.repo.path(fixtures.T1).read_text())

    def test_correction_rejects_swapped_roles_changed_body_and_pass_substitution(self):
        self.assertIn("RETRY paired review reply 2", self.submit(PASS, NEGATIVE)[1])
        for first, second in ((FAIL, PASS), (PASS, PASS), (PASS, FAIL.replace("major", "minor")),
                              (PASS.replace("Scope", "Other scope"), FAIL)):
            with self.subTest(first=first, second=second):
                self.assertIn("RETRY paired review reply 2", self.submit(first, second)[1])
        self.assertNotEqual(self.submit(PASS, FAIL, member=1)[0], 0)
        self.replies[1].unlink()
        code, reply = self.flow.repo.flow("verdict", str(self.replies[0]), **self.flow.env)
        self.assertEqual(code, 0, reply)
        self.assertIn("RETRY paired review reply 2", reply)
        self.assertEqual(self.submit(PASS, FAIL.rstrip("\n")), (0, "OK"))
        self.assertIn("already recorded", self.submit(PASS, FAIL)[1])

    def test_prompt_plan_and_checkout_changes_block_a_valid_correction(self):
        self.assertIn("RETRY paired review reply", self.submit(NEGATIVE, PASS)[1])
        prompt = self.prompts[0]
        original = prompt.read_bytes()
        prompt.write_bytes(original + b"changed\n")
        self.assertIn("prompt changed", self.submit(FAIL, PASS)[1])
        prompt.write_bytes(original)
        commands = self.flow.repo.path("plans/f/commands.md")
        original = commands.read_bytes()
        commands.write_bytes(original + b"Health: off\n")
        self.assertIn("approved plan changed", self.submit(FAIL, PASS)[1])
        commands.write_bytes(original)
        self.assertEqual(self.submit(FAIL, PASS), (0, "OK"))

    def test_stale_revision_cannot_accept_the_corrected_reply(self):
        self.assertIn("RETRY paired review reply", self.submit(NEGATIVE, PASS)[1])
        self.flow.write("unrelated.txt", "unrelated\n")
        self.flow.repo.commit("different review revision")
        self.assertIn("stale review assignment", self.submit(FAIL, PASS)[1])

    def test_valid_approval_stop_in_the_other_reply_is_preserved(self):
        ask = ('ENGINEERING: {"action":"ask","summary":"Expand scope","reason":"Need change",'
               '"evidence":"New dependency","alternatives":"Existing vendor",'
               '"impact":"New runtime dependency","recommendation":"Keep existing"}\n'
               'STATUS: blocked\nEVIDENCE: Approval needed\n')
        self.assertIn("Engineering approval required", self.submit(NEGATIVE, ask)[1])
        self.assertIn("Engineering approval required", self.submit(FAIL, PASS)[1])
