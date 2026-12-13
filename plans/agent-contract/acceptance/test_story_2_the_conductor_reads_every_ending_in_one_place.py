"""Story 2: one parser, `feature_flow.conductor.contract.parse(text, role)`, reads every agent's reply, and `verdict`
(reviews and consults) records what it reads.

The Python tests call the public parser the spec names. The drive tests save a reply to a file and run `verdict`
through scripts/flow.py, as the orchestrator does."""

import unittest

from acc_support import Drive, T1, load_contract

ROLE_KEYS = {"builder", "reviewer", "tester", "scout", "consultant", "planner", "plan-reviewer", "lens", "skeptic",
             "decider"}
# role key -> (a legacy line that means done, its role's old last line text)
DONE_LINE = {"builder": "", "tester": "", "scout": "", "reviewer": "REVIEW: PASS", "consultant": "ANSWER: GIVEN",
             "planner": "PLAN: READY", "plan-reviewer": "PLAN-REVIEW: PASS", "lens": "LENS: DONE",
             "skeptic": "SKEPTIC: DONE", "decider": "DECIDE: rebuild build it again"}


def reply(status, evidence="ran the command, it printed ok", ask=None, last=""):
    lines = ["Some findings first.", "", "STATUS: %s" % status, "EVIDENCE: %s" % evidence]
    if ask:
        lines.append("ASK: %s" % ask)
    if last:
        lines.append(last)
    return "\n".join(lines) + "\n"


class Parse(unittest.TestCase):
    def setUp(self):
        self.contract = load_contract(self)

    # - `feature_flow.conductor.contract.parse(text, role)` returns the status, evidence, ask target, old last line
    #   and any problem for a reply of each role key in `contract.ROLES`.
    def test_roles_holds_each_role_key(self):
        self.assertEqual(set(self.contract.ROLES), ROLE_KEYS)

    def test_parse_reads_status_and_evidence_for_every_role(self):
        for role in sorted(ROLE_KEYS):
            with self.subTest(role=role):
                got = self.contract.parse(reply("done", last=DONE_LINE[role]), role)
                self.assertEqual(got.status, "done")
                self.assertIn("ran the command, it printed ok", got.evidence)
                self.assertEqual(got.problem, "")
                self.assertIsNone(got.ask)
                if DONE_LINE[role]:
                    self.assertIn(DONE_LINE[role].split()[0], str(got.legacy))
                else:
                    self.assertIsNone(got.legacy)

    def test_a_reply_with_only_the_old_last_line_is_read_as_the_same_status(self):
        for role in sorted(ROLE_KEYS):
            if DONE_LINE[role]:
                with self.subTest(role=role):
                    got = self.contract.parse("All fine.\n%s\n" % DONE_LINE[role], role)
                    self.assertEqual((got.status, got.problem), ("done", ""))

    def test_the_old_ask_and_fail_lines_map_to_their_statuses(self):
        p = self.contract.parse
        got = p("Q\nREVIEW: ASK po\n", "reviewer")
        self.assertEqual((got.status, got.ask), ("ask", "po"))
        self.assertEqual(p("x\nREVIEW: FAIL\n", "reviewer").status, "fail")
        got = p("x\nANSWER: USER\n", "consultant")
        self.assertEqual((got.status, got.ask), ("ask", "user"))
        self.assertEqual(p("x\nANSWER: GIVEN\n", "consultant").status, "done")
        self.assertEqual(p("x\nPLAN: QUESTIONS\n", "planner").status, "ask")
        self.assertEqual(p("x\nPLAN: READY\n", "planner").status, "done")
        self.assertEqual(p("x\nPLAN-REVIEW: FAIL\n", "plan-reviewer").status, "fail")
        self.assertEqual(p("x\nPLAN-REVIEW: PASS\n", "plan-reviewer").status, "done")

    def test_the_contract_ask_line_names_its_target(self):
        got = self.contract.parse(reply("ask", ask="architect", last="REVIEW: ASK architect"), "reviewer")
        self.assertEqual((got.status, got.ask, got.problem), ("ask", "architect", ""))
        got = self.contract.parse(reply("ask", ask="designer"), "builder")
        self.assertEqual((got.status, got.ask, got.problem), ("ask", "designer", ""))

    def test_a_blocked_reply_needs_no_old_line(self):
        for role in sorted(ROLE_KEYS):
            with self.subTest(role=role):
                got = self.contract.parse(reply("blocked", "the tool timed out"), role)
                self.assertEqual(got.status, "blocked")
                self.assertIn("the tool timed out", got.evidence)

    # - "(as today's `RETRY no review verdict` and `RETRY no answer`)"
    def test_a_reply_without_an_old_line_has_no_status_and_a_problem(self):
        got = self.contract.parse("I looked at it and it seems fine.\n", "reviewer")
        self.assertIsNone(got.status)
        self.assertEqual(got.problem, "no review verdict")
        got = self.contract.parse("I looked at it and it seems fine.\n", "consultant")
        self.assertIsNone(got.status)
        self.assertEqual(got.problem, "no answer")

    # - "A reviewer reply ... whose `STATUS:` line disagrees with its `REVIEW:` line ..."
    def test_status_and_review_that_disagree_are_a_problem_naming_both(self):
        got = self.contract.parse(reply("done", last="REVIEW: FAIL"), "reviewer")
        self.assertNotEqual(got.problem, "")
        for word in ("done", "FAIL"):
            self.assertIn(word, got.problem)

    def test_an_ask_role_that_differs_from_the_review_ask_role_is_a_problem_naming_both(self):
        got = self.contract.parse(reply("ask", ask="architect", last="REVIEW: ASK po"), "reviewer")
        self.assertNotEqual(got.problem, "")
        for word in ("architect", "po"):
            self.assertIn(word, got.problem)

    # - "A reviewer reply may also hold `LEVEL: 1|2|3` lines; ... the highest counts"
    def test_the_highest_level_counts(self):
        got = self.contract.parse("LEVEL: 2\nmore\nLEVEL: 3\nLEVEL: 1\nREVIEW: PASS\n", "reviewer")
        self.assertEqual(got.level, 3)
        self.assertEqual(self.contract.parse("REVIEW: PASS\n", "reviewer").level, 0)

    # - "`RULING:` stays a line above them that the same parser reads."
    def test_the_ruling_line_is_read_for_a_consultant(self):
        p = self.contract.parse
        self.assertEqual(p("Why.\nRULING: TEST WRONG\nANSWER: GIVEN\n", "consultant").ruling, "test")
        self.assertEqual(p("Why.\nRULING: CODE WRONG\nSTATUS: done\nEVIDENCE: e\nANSWER: GIVEN\n", "consultant").ruling, "code")
        self.assertEqual(p("Why.\nANSWER: GIVEN\n", "consultant").ruling, "")

    # - "The last matching line of each kind counts. Unknown lines are ignored."
    def test_the_last_line_of_each_kind_counts_and_unknown_lines_are_ignored(self):
        text = ("[subagent harness: finished]\nSTATUS: fail\nEVIDENCE: first try\nwords\nmore words\n"
                "STATUS: done\nrandom: thing\nEVIDENCE: second try\nREVIEW: PASS\n")
        got = self.contract.parse(text, "reviewer")
        self.assertEqual((got.status, got.problem), ("done", ""))
        self.assertIn("second try", got.evidence)

    # - edge case: "Contract lines indented, bulleted or in a code fence | not read"
    def test_indented_bulleted_or_fenced_lines_are_not_read(self):
        for text in ("  STATUS: done\n  REVIEW: PASS\n", "- STATUS: done\n- REVIEW: PASS\n",
                     "```\nSTATUS: done\nEVIDENCE: e\nREVIEW: PASS\n```\n"):
            with self.subTest(text=text):
                got = self.contract.parse(text, "reviewer")
                self.assertIsNone(got.status)
                self.assertEqual(got.problem, "no review verdict")

    # - "`parse_each(text, role) -> [Reply]`: one `Reply` per reply in a file that holds several, split after each old
    #   last line (a pair review)."
    def test_parse_each_gives_one_reply_per_old_last_line(self):
        text = (reply("done", last="REVIEW: PASS") + "\n[second reviewer]\n" + reply("fail", last="REVIEW: FAIL"))
        got = self.contract.parse_each(text, "reviewer")
        self.assertEqual([r.status for r in got], ["done", "fail"])

    # - The `decider`: "A decide reply's `DECIDE: <option id> <reason>` line is read as today."
    def test_a_decide_reply_is_read_through_the_contract(self):
        got = self.contract.parse("Reasoning.\nSTATUS: done\nEVIDENCE: read the findings\nDECIDE: rebuild try again\n", "decider")
        self.assertEqual((got.status, got.problem), ("done", ""))
        self.assertIn("rebuild", str(got.legacy))


class ReviewVerdicts(Drive):
    """A reviewer's reply through `verdict`, one ticket at the review hand-out."""

    def reviewing(self, **env):
        env.setdefault("FLOW_SCOUTS", "off")
        env.setdefault("FLOW_TICKETS_PER_SESSION", "99")
        self.setup_plan((("01-a", "A", "—", ["Level: 2"]),), **env)
        self.assertTrue(self.next().startswith("BUILD"))
        self.build(T1)
        self.assertTrue(self.next().startswith("REVIEW"))

    def parsed(self, text, role="reviewer"):
        return load_contract(self).parse(text, role)

    # - A reviewer reply that ends only with `REVIEW: PASS`, `REVIEW: FAIL` or `REVIEW: ASK <role>` is recorded by
    #   `verdict` exactly as today (`OK`; the log gets `VERDICT-PASS`, `VERDICT-FAIL` or `VERDICT-ASK:<ROLE>`).
    def test_old_review_endings_are_recorded_as_today(self):
        for text, event, status in (("fine\nREVIEW: PASS\n", "VERDICT-PASS", "done"),
                                    ("1. blocker x.py: wrong - fix it\n\nREVIEW: FAIL\n", "VERDICT-FAIL", "fail"),
                                    ("## Question\n\nWhich one?\n\nREVIEW: ASK po\n", "VERDICT-ASK:PO", "ask")):
            with self.subTest(event=event):
                self.reviewing()
                self.assertEqual(self.verdict(text), (0, "OK"))
                self.assertIn(event, self.log())
                self.assertEqual(self.parsed(text).status, status)  # the one parser reads what verdict recorded

    # - A reviewer reply with `STATUS: fail`, `EVIDENCE: ...` and then `REVIEW: FAIL` is recorded as a fail.
    def test_a_contract_fail_reply_is_recorded_as_a_fail(self):
        self.reviewing()
        text = ("1. blocker x.py: wrong - fix it\n\nSTATUS: fail\nEVIDENCE: ran the check, it printed 1 failure\n"
                "REVIEW: FAIL\n")
        self.assertEqual(self.verdict(text), (0, "OK"))
        self.assertIn("VERDICT-FAIL", self.log())
        got = self.parsed(text)
        self.assertEqual((got.status, got.problem), ("fail", ""))
        self.assertIn("ran the check", got.evidence)

    # - A reply whose `STATUS:` line disagrees with its `REVIEW:` line (`STATUS: done` over `REVIEW: FAIL`) gets
    #   `RETRY` with a line that names both, and no verdict is recorded.
    def test_status_done_over_review_fail_gets_retry_naming_both_and_records_nothing(self):
        self.reviewing()
        rc, out = self.verdict("1. blocker x.py: wrong\n\nSTATUS: done\nEVIDENCE: ran it\nREVIEW: FAIL\n")
        self.assertEqual(rc, 0, out)
        self.assertTrue(out.startswith("RETRY "), out)
        self.assertIn("done", out)
        self.assertIn("FAIL", out)
        self.assertNotIn("VERDICT-FAIL", self.log())
        self.assertNotIn("VERDICT-PASS", self.log())

    # - ... or whose `ASK:` role differs from the `REVIEW: ASK` role, gets `RETRY` with a line that names both
    def test_an_ask_role_that_differs_gets_retry_naming_both_and_records_nothing(self):
        self.reviewing()
        rc, out = self.verdict("## Question\n\nWhich?\n\nSTATUS: ask\nEVIDENCE: read the spec\nASK: architect\n"
                               "REVIEW: ASK po\n")
        self.assertTrue(out.startswith("RETRY "), out)
        self.assertIn("architect", out)
        self.assertIn("po", out)
        self.assertNotIn("VERDICT-ASK", self.log())

    # - A reviewer reply that ends `STATUS: blocked` and `EVIDENCE: <why>` with no `REVIEW:` line gets
    #   `RETRY blocked: <why>`. The existing retry limit then stops the run, as it does for a reply with no verdict.
    def test_a_blocked_reply_gets_retry_blocked_and_the_retry_limit_stops_the_run(self):
        self.reviewing(FLOW_MAX_RETRIES="1")
        self.assertEqual(self.verdict("I could not run the tests.\n\nSTATUS: blocked\nEVIDENCE: the test tool timed out\n"),
                         (0, "RETRY blocked: the test tool timed out"))
        rc, out = self.flow("next")
        self.assertEqual(rc, 1, out)
        self.assertIn("no review verdict", out)

    # - A consultant reply ending `ANSWER: GIVEN` or `ANSWER: USER`, with or without `RULING:` above it and with or
    #   without contract lines, is recorded as today.
    def test_consultant_endings_are_recorded_as_today(self):
        cases = (("## Answer\n\nPut it in cache.py.\n\nANSWER: GIVEN\n", "ANSWER-GIVEN"),
                 ("## Answer\n\nPut it in cache.py.\n\nSTATUS: done\nEVIDENCE: read store.py\nANSWER: GIVEN\n", "ANSWER-GIVEN"),
                 ("## Answer\n\nOnly you can say.\n\nSTATUS: ask\nEVIDENCE: no spec line\nASK: user\nANSWER: USER\n",
                  "ANSWER-USER"),
                 ("## Answer\n\nIt is a cost call.\n\nANSWER: USER\n", "ANSWER-USER"))
        for text, event in cases:
            with self.subTest(text=text):
                self.setup_plan((("01-a", "A", "—", ["Level: 2"]),), FLOW_SCOUTS="off", FLOW_TICKETS_PER_SESSION="99")
                self.next()
                self.append(T1, "\n## Ask: architect\n\nShould the cache live in store.py?\n")
                self.assertTrue(self.next().startswith("ASK architect"))
                self.assertEqual(self.verdict(text), (0, "OK"))
                self.assertIn(event, self.log())
                got = self.parsed(text, "consultant")
                self.assertEqual((got.status, got.problem), ("done" if "GIVEN" in text else "ask", ""))

    def test_a_consultant_ruling_above_the_answer_is_still_recorded(self):
        self.setup_plan((("01-a", "A", "—", ["Level: 2"]),), FLOW_SCOUTS="off", FLOW_TICKETS_PER_SESSION="99")
        self.next()
        self.append(T1, "\n## Ask: po\n\nMust it say done?\n")
        self.assertTrue(self.next().startswith("ASK po"))
        text = "## Answer\n\nYes.\n\nRULING: CODE WRONG\n\nSTATUS: done\nEVIDENCE: read spec.md\nANSWER: GIVEN\n"
        self.assertEqual(self.verdict(text), (0, "OK"))
        self.assertIn("ANSWER-GIVEN", self.log())
        self.assertEqual(self.parsed(text, "consultant").ruling, "code")

    # - Lines the parser does not know are ignored wherever they are, including a line the agent harness puts in
    #   front of a reply.
    def test_unknown_lines_and_a_harness_marker_are_ignored(self):
        self.reviewing()
        text = ("[agent harness: subagent reply follows]\n\nlooked at x.py\nSTATUS: done\nsome stray line\n"
                "EVIDENCE: ran the check\nanother stray line\nREVIEW: PASS\n")
        self.assertEqual(self.verdict(text), (0, "OK"))
        self.assertIn("VERDICT-PASS", self.log())
        self.assertEqual(self.parsed(text).status, "done")

    # - Edge case: contract lines indented, bulleted or in a code fence are not read.
    def test_a_fenced_ending_is_not_read_by_verdict(self):
        self.reviewing()
        self.assertEqual(self.verdict("My ending would be:\n```\nSTATUS: done\nEVIDENCE: e\nREVIEW: PASS\n```\n"),
                         (0, "RETRY no review verdict"))

    # - A pair review's file (two replies, one after the other) still gives one verdict per reply.
    def test_a_pair_review_file_gives_one_verdict_per_reply(self):
        self.reviewing(FLOW_REVIEWERS="2")
        first = "Quality is fine.\n\nSTATUS: done\nEVIDENCE: read the diff\nREVIEW: PASS\n"
        second = "1. blocker x.py: wrong - fix it\n\nSTATUS: fail\nEVIDENCE: ran the check\nREVIEW: FAIL\n"
        self.assertEqual(self.verdict(first + "\n" + second), (0, "OK"))
        self.assertIn("VERDICT-FAIL", self.log())  # the pair verdict rule is unchanged: a FAIL wins
        self.assertEqual([r.status for r in load_contract(self).parse_each(first + "\n" + second, "reviewer")],
                         ["done", "fail"])


if __name__ == "__main__":
    unittest.main()
