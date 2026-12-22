"""The agent contract: one parser reads every role's reply, and `verdict` records what it reads."""

import importlib
import shutil
import sys
import unittest

from helpers import ROOT, Repo

sys.path.insert(0, str(ROOT))

contract = importlib.import_module("skywrights.conductor.contract")

# role key -> (statuses, a done reply's old last line or "")
TABLE = {
    "builder": (("done", "ask", "blocked"), ""),
    "reviewer": (("done", "fail", "ask", "blocked"), "REVIEW: PASS"),
    "tester": (("done", "blocked"), ""),
    "scout": (("done", "blocked"), ""),
    "consultant": (("done", "ask", "blocked"), "ANSWER: GIVEN"),
    "planner": (("done", "ask", "blocked"), "PLAN: READY"),
    "plan-reviewer": (("done", "fail", "blocked"), "PLAN-REVIEW: PASS"),
    "lens": (("done", "blocked"), "LENS: DONE"),
    "skeptic": (("done", "blocked"), "SKEPTIC: DONE"),
    "decider": (("done", "blocked"), "DECIDE: rebuild build it again"),
}


def reply(status, evidence="ran it, it printed ok", ask=None, last=""):
    lines = ["Findings first.", "", "STATUS: %s" % status, "EVIDENCE: %s" % evidence]
    if ask:
        lines.append("ASK: %s" % ask)
    if last:
        lines.append(last)
    return "\n".join(lines) + "\n"


class Table(unittest.TestCase):
    def test_the_module_holds_the_statuses_targets_and_every_role(self):
        self.assertEqual(contract.STATUSES, ("done", "fail", "ask", "blocked"))
        self.assertEqual(contract.TARGETS, ("architect", "designer", "po", "tester", "reviewer", "user"))
        self.assertEqual(set(contract.ROLES), set(TABLE))

    def test_each_role_may_use_the_statuses_of_the_table(self):
        for role, (statuses, _) in TABLE.items():
            with self.subTest(role=role):
                self.assertEqual(tuple(contract.ROLES[role].statuses), statuses)

    def test_a_status_the_role_may_not_use_is_a_problem(self):
        got = contract.parse(reply("fail"), "builder")
        self.assertNotEqual(got.problem, "")
        self.assertIn("fail", got.problem)

    def test_each_role_reads_a_contract_ending_with_its_old_line(self):
        for role, (_, last) in TABLE.items():
            with self.subTest(role=role):
                got = contract.parse(reply("done", last=last), role)
                self.assertEqual((got.status, got.problem), ("done", ""))
                self.assertIn("ran it", got.evidence)
                self.assertIsNone(got.ask)
                if last:
                    self.assertIn(last.split()[0], str(got.legacy))
                else:
                    self.assertIsNone(got.legacy)

    def test_each_role_with_an_old_line_reads_it_alone(self):
        for role, (_, last) in TABLE.items():
            if last:
                with self.subTest(role=role):
                    got = contract.parse("All fine.\n%s\n" % last, role)
                    self.assertEqual((got.status, got.problem, got.evidence), ("done", "", ""))

    def test_each_role_reads_a_blocked_ending_without_an_old_line(self):
        for role in TABLE:
            with self.subTest(role=role):
                got = contract.parse(reply("blocked", "the tool timed out"), role)
                self.assertEqual(got.status, "blocked")
                self.assertEqual(got.problem, "blocked: the tool timed out")

    def test_the_old_ask_and_fail_lines_map_to_statuses(self):
        got = contract.parse("Q\nREVIEW: ASK po\n", "reviewer")
        self.assertEqual((got.status, got.ask), ("ask", "po"))
        self.assertEqual(contract.parse("x\nREVIEW: FAIL\n", "reviewer").status, "fail")
        got = contract.parse("x\nANSWER: USER\n", "consultant")
        self.assertEqual((got.status, got.ask), ("ask", "user"))
        self.assertEqual(contract.parse("x\nPLAN: QUESTIONS\n", "planner").status, "ask")
        self.assertEqual(contract.parse("x\nPLAN-REVIEW: FAIL\n", "plan-reviewer").status, "fail")

    def test_a_reply_without_its_old_line_has_the_old_problem_text(self):
        for role, text in (("reviewer", "no review verdict"), ("consultant", "no answer")):
            got = contract.parse("It seems fine.\n", role)
            self.assertEqual((got.status, got.problem), (None, text))

    def test_a_builder_ask_needs_its_target(self):
        got = contract.parse(reply("ask", ask="architect"), "builder")
        self.assertEqual((got.status, got.ask, got.problem), ("ask", "architect", ""))
        self.assertNotEqual(contract.parse(reply("ask"), "builder").problem, "")


class Disagreement(unittest.TestCase):
    def test_a_status_that_disagrees_with_the_old_line_names_both(self):
        got = contract.parse(reply("done", last="REVIEW: FAIL"), "reviewer")
        self.assertIsNone(got.status)
        self.assertIn("done", got.problem)
        self.assertIn("REVIEW: FAIL", got.problem)

    def test_an_ask_role_that_differs_names_both(self):
        got = contract.parse(reply("ask", ask="architect", last="REVIEW: ASK po"), "reviewer")
        self.assertIn("architect", got.problem)
        self.assertIn("po", got.problem)

    def test_the_old_line_with_contract_lines_that_agree_is_clean(self):
        got = contract.parse(reply("ask", ask="po", last="REVIEW: ASK po"), "reviewer")
        self.assertEqual((got.status, got.ask, got.problem), ("ask", "po", ""))


class Lines(unittest.TestCase):
    def test_the_last_line_of_each_kind_counts_and_unknown_lines_are_ignored(self):
        text = ("[harness marker]\nSTATUS: fail\nEVIDENCE: first\nwords\nSTATUS: done\nkey: value\n"
                "EVIDENCE: second\nREVIEW: FAIL\nREVIEW: PASS\n")
        got = contract.parse(text, "reviewer")
        self.assertEqual((got.status, got.problem, got.evidence), ("done", "", "second"))

    def test_indented_bulleted_and_fenced_lines_are_not_read(self):
        for text in ("  STATUS: done\n  REVIEW: PASS\n", "- STATUS: done\n- REVIEW: PASS\n",
                     "```\nSTATUS: done\nEVIDENCE: e\nREVIEW: PASS\n```\n"):
            with self.subTest(text=text):
                got = contract.parse(text, "reviewer")
                self.assertEqual((got.status, got.problem), (None, "no review verdict"))

    def test_the_highest_level_counts(self):
        self.assertEqual(contract.parse("LEVEL: 2\nLEVEL: 3\nLEVEL: 1\nREVIEW: PASS\n", "reviewer").level, 3)
        self.assertEqual(contract.parse("REVIEW: PASS\n", "reviewer").level, 0)

    def test_the_ruling_is_read_for_a_consultant(self):
        self.assertEqual(contract.parse("RULING: TEST WRONG\nANSWER: GIVEN\n", "consultant").ruling, "test")
        self.assertEqual(contract.parse("RULING: CODE WRONG\nANSWER: GIVEN\n", "consultant").ruling, "code")
        self.assertEqual(contract.parse("ANSWER: GIVEN\n", "consultant").ruling, "")

    def test_a_decide_line_gives_the_option_and_the_reason(self):
        got = contract.parse("Why.\nSTATUS: done\nEVIDENCE: read it\nDECIDE: rebuild try again\n", "decider")
        self.assertEqual((got.status, got.problem), ("done", ""))
        self.assertEqual(got.legacy[1], ("rebuild", "try again"))

    def test_a_pair_file_gives_one_reply_per_old_line(self):
        text = reply("done", last="REVIEW: PASS") + "\n[second]\n" + reply("fail", last="REVIEW: FAIL")
        self.assertEqual([r.status for r in contract.parse_each(text, "reviewer")], ["done", "fail"])
        self.assertEqual(contract.parse_each("nothing\n", "reviewer"), [])

    def test_section_after_stops_at_a_contract_line(self):
        from skywrights.conductor.replies import section_after
        text = "## Question\n\nWhich one?\n\nSTATUS: ask\nEVIDENCE: e\nASK: po\nREVIEW: ASK po\n"
        self.assertEqual(section_after(text, "## Question"), "Which one?")
        for line in ("EVIDENCE: e", "ASK: po"):
            self.assertEqual(section_after("## Question\n\nQ\n" + line + "\nmore\n", "## Question"), "Q")

    def test_the_old_patterns_stay_importable_from_replies(self):
        from skywrights.conductor import replies
        self.assertTrue(replies.VERDICT.match("REVIEW: PASS"))
        self.assertTrue(replies.ANSWER.match("ANSWER: USER"))


class Verdicts(unittest.TestCase):
    """`verdict` in a session that reviews each ticket (the review cadence of careful)."""

    def setUp(self):
        self.repo = Repo()
        flow = self.repo.flow
        self.repo.flow = lambda *args, **env: flow(*args, **dict({"review": "ticket"}, **env))
        for folder in ("agents", "guides"):
            shutil.copytree(str(ROOT / folder), str(self.repo.path(folder)))
        self.repo.commit("prompts")
        self.repo.flow("next")
        self.repo.resolve("plans/f/tasks/01-a.md")
        self.assertTrue(self.repo.flow("next")[1].startswith("REVIEW"))

    def tearDown(self):
        self.repo.close()

    def verdict(self, text):
        path = self.repo.dir.parent / (self.repo.dir.name + "-reply.txt")
        path.write_text(text, encoding="utf-8")
        self.addCleanup(path.unlink, missing_ok=True)
        return self.repo.flow("verdict", str(path))

    def test_old_endings_are_recorded_as_before(self):
        self.assertEqual(self.verdict("fine\nREVIEW: PASS\n"), (0, "OK"))
        self.assertIn("VERDICT-PASS", self.repo.log())

    def test_a_bracketed_blocker_overrides_pass(self):
        self.assertEqual(self.verdict("- [blocker] missing check\nREVIEW: PASS"), (0, "OK"))
        self.assertTrue(self.repo.flow("next")[1].startswith("BUILD "))
        self.assertIn("missing check", self.repo.path("plans/f/tasks/01-a.md").read_text())

    def test_a_contract_ending_is_recorded(self):
        self.assertEqual(self.verdict("1. blocker x: wrong\n\nSTATUS: fail\nEVIDENCE: ran it\nREVIEW: FAIL\n"),
                         (0, "OK"))
        self.assertIn("VERDICT-FAIL", self.repo.log())

    def test_a_disagreeing_status_with_a_blocker_preserves_the_failure(self):
        rc, out = self.verdict("1. blocker x: wrong\n\nSTATUS: done\nEVIDENCE: ran it\nREVIEW: FAIL\n")
        self.assertNotEqual(rc, 0)
        self.assertIn("retained unresolved", out)
        self.assertNotEqual(self.verdict("REVIEW: PASS")[0], 0)
        self.assertTrue(self.repo.flow("next")[1].startswith("BUILD "))
        self.assertIn("blocker x: wrong", self.repo.path("plans/f/tasks/01-a.md").read_text())

    def test_a_disagreeing_status_without_findings_gets_retry(self):
        rc, out = self.verdict("STATUS: done\nEVIDENCE: ran it\nREVIEW: ASK po\n")
        self.assertEqual(rc, 0, out)
        self.assertTrue(out.startswith("RETRY "), out)
        self.assertIn("done", out)
        self.assertIn("ASK po", out)
        self.assertNotIn("VERDICT-FAIL", self.repo.log())

    def test_an_unconsumed_failure_cannot_be_replaced(self):
        self.assertEqual(self.verdict("1. blocker login failed\nREVIEW: FAIL"), (0, "OK"))
        self.assertIn("already recorded", self.verdict("REVIEW: PASS")[1])
        self.assertTrue(self.repo.flow("next")[1].startswith("BUILD "))
        self.assertIn("login failed", self.repo.path("plans/f/tasks/01-a.md").read_text())

    def test_undoing_a_reviewer_edit_does_not_erase_a_conflict(self):
        ticket = self.repo.path("plans/f/tasks/01-a.md")
        ticket.write_text(ticket.read_text() + "\nreviewer edit\n")
        rc, out = self.verdict("1. blocker login failed\nREVIEW: FAIL\nREVIEW: PASS")
        self.assertNotEqual(rc, 0, out)
        self.assertIn("retained unresolved", out)
        self.assertTrue(self.repo.flow("next")[1].startswith("BUILD "))
        self.assertIn("login failed", ticket.read_text())
        self.assertNotIn("reviewer edit", ticket.read_text())

    def test_one_review_with_conflicting_endings_cannot_pass(self):
        rc, out = self.verdict("REVIEW: FAIL\nREVIEW: PASS")
        self.assertNotEqual(rc, 0)
        self.assertIn("retained unresolved", out)
        self.assertTrue(self.repo.flow("next")[1].startswith("BUILD "))

    def test_a_disagreeing_ask_role_gets_retry_naming_both(self):
        rc, out = self.verdict("## Question\n\nQ?\n\nSTATUS: ask\nEVIDENCE: e\nASK: architect\nREVIEW: ASK po\n")
        self.assertTrue(out.startswith("RETRY "), out)
        self.assertIn("architect", out)
        self.assertIn("po", out)
        self.assertNotIn("VERDICT-ASK", self.repo.log())

    def test_a_blocked_reply_gets_retry_blocked(self):
        self.assertEqual(self.verdict("No.\n\nSTATUS: blocked\nEVIDENCE: the tool timed out\n"),
                         (0, "RETRY blocked: the tool timed out"))
        self.assertNotIn("VERDICT-PASS", self.repo.log())

    def test_a_reply_with_no_verdict_keeps_its_retry_text(self):
        self.assertEqual(self.verdict("no verdict here\n"), (0, "RETRY no review verdict"))


class LongLineTest(unittest.TestCase):
    def test_a_long_line_with_inner_spaces_is_read_fast(self):
        import time
        for text in ("EVIDENCE: a" + " " * 40000 + "x\nSTATUS: done\n",
                     "DECIDE: pick " + "a" + " " * 40000 + "x\n"):
            start = time.monotonic()
            contract.parse(text, "decider" if text.startswith("DECIDE") else "builder")
            self.assertLess(time.monotonic() - start, 1.0)


class RoundFour(unittest.TestCase):
    def test_an_unclosed_fence_hides_nothing(self):
        for text in ("finding:\n```\nfoo\nREVIEW: PASS\n", "see ```x``` here\nREVIEW: PASS\n",
                     "````\n```\nx\n````\nREVIEW: PASS\n"):
            self.assertEqual(contract.parse(text, "reviewer").status, "done", text)

    def test_a_closed_fence_still_hides_its_lines(self):
        self.assertEqual(contract.parse("```\nREVIEW: PASS\n```\n", "reviewer").problem, "no review verdict")
        self.assertEqual(contract.parse("````\n```\nREVIEW: PASS\n````\n", "reviewer").problem,
                         "no review verdict")

    def test_a_status_line_after_the_last_old_line_is_not_a_reply(self):
        text = "a\nREVIEW: PASS\nb\nREVIEW: PASS\nSTATUS: done\n"
        self.assertEqual([r.problem for r in contract.parse_each(text, "reviewer")], ["", ""])

    def test_a_trailing_blocked_reply_still_counts(self):
        text = "a\nREVIEW: PASS\nb\nSTATUS: blocked\nEVIDENCE: down\n"
        self.assertEqual([r.status for r in contract.parse_each(text, "reviewer")], ["done", "blocked"])

    def test_section_after_stops_only_at_a_real_contract_line(self):
        from skywrights.conductor.replies import section_after
        text = "## Question\nQ\nASK: who owns this?\nSTATUS: unsure\nEVIDENCE note\nmore\nASK: po\nlast\n"
        self.assertEqual(section_after(text, "## Question"), "Q\nASK: who owns this?\nSTATUS: unsure\nEVIDENCE note\nmore")


class Ambiguity(unittest.TestCase):
    PAIRS = (("planner", "PLAN: QUESTIONS\nPLAN: READY"), ("planner", "PLAN: READY\nPLAN: QUESTIONS"),
             ("consultant", "ANSWER: USER\nANSWER: GIVEN"), ("builder", "STATUS: blocked\nEVIDENCE: x\nSTATUS: done"),
             ("builder", "STATUS: done\nEVIDENCE: x\nSTATUS: ask\nASK: po"),
             ("builder", "STATUS: ask\nASK: po\nASK: user\nEVIDENCE: x"))

    def test_conflicting_decision_lines_are_ambiguous_when_managed(self):
        for role, text in self.PAIRS:
            with self.subTest(text=text):
                got = contract.parse(text + "\n", role, strict=True)
                self.assertIsNone(got.status)
                self.assertIn("ambiguous", got.problem)

    def test_legacy_parsing_still_takes_the_last_line(self):
        self.assertEqual(contract.parse("PLAN: QUESTIONS\nPLAN: READY\n", "planner").status, "done")
        self.assertEqual(contract.parse("ANSWER: USER\nANSWER: GIVEN\n", "consultant").status, "done")
        self.assertEqual(contract.parse("STATUS: blocked\nEVIDENCE: x\nSTATUS: done\n", "builder").status, "done")

    def test_identical_duplicates_and_fenced_examples_are_fine_when_managed(self):
        self.assertEqual(contract.parse("PLAN: READY\nPLAN: READY\n", "planner", strict=True).status, "done")
        text = "```\nPLAN: QUESTIONS\n```\nPLAN: READY\n"
        self.assertEqual(contract.parse(text, "planner", strict=True).status, "done")

    def test_the_shared_scanner_serves_the_checklist_and_the_contract(self):
        from skywrights.plan import tickets
        self.assertIs(contract._live, tickets.live_lines)


if __name__ == "__main__":
    unittest.main()
