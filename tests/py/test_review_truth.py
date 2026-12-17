"""A review's verdict is judged on everything the reviewers said, and a reviewer is told the Test command passed only
when it ran: blockers late in a long reply still send the ticket back, each pair reviewer's question goes to the role
it asked, and a plan with no Test command never gets a "the whole Test command passed" note."""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import test_gate_note as gn
from helpers import ROOT

sys.path.insert(0, str(ROOT))

from feature_flow.conductor import buildchecks, contract, paired
from feature_flow.conductor.phases import review
from feature_flow.verify import checks, gate


def reviewer(case, text, kind, level=2):
    """record_verdict of text as a review of kind (single or pair) on a stand-in workspace."""
    tmp = tempfile.TemporaryDirectory()
    case.addCleanup(tmp.cleanup)
    folder = Path(tmp.name)
    reply = folder / "reply.txt"
    reply.write_text(text, encoding="utf8")
    ws = Mock(all={}, st={"review_pass": kind, "level": level}, findings_file=folder / "findings",
              feature="f", state_file=folder / "state", lane=0, folder=folder)
    ws.get = lambda key, default="": ws.st.get(key, default)
    ws.num = lambda key: int(ws.st.get(key, 0))
    if kind == "pair":
        ws.st["review_sha"] = "a" * 40
        paired.assign(ws)
        jobs = paired.paths(ws)
        parts = contract.split_each(text, "reviewer")
        case.assertEqual(len(parts), 2)
        for path, part in zip(jobs, parts):
            path.write_text(part, encoding="utf8")
        reply = jobs[0]
    with patch.object(paired.git, "head", return_value="a" * 40):
        case.assertEqual(review.record_verdict(ws, reply), "OK")
    return ws


def question(role, text):
    return "## Question\n%s\nSTATUS: ask\nEVIDENCE: e\nASK: %s\nREVIEW: ASK %s\n" % (text, role, role)


class LateFindings(unittest.TestCase):
    """FF-04: the policy reads every line of a failed review, not the first 120."""

    def test_a_blocker_after_a_long_major_sends_the_ticket_back_wherever_it_stands(self):
        for filler in (117, 118, 119, 400):
            with self.subTest(blocker_line=filler + 2):
                ws = reviewer(self, "1. major fix\n" + "detail\n" * filler + "2. blocker crash\nREVIEW: FAIL\n",
                              "single")
                self.assertEqual(ws.st["verdict"], "fail")
                self.assertEqual(review.review.on_fail(2, 2, "single", ws.findings_file.read_text()), "send_back")

    def test_a_major_only_review_still_passes_with_followups_late_in_the_rounds(self):
        ws = reviewer(self, "1. major fix\n" + "detail\n" * 300 + "REVIEW: FAIL\n", "single")
        self.assertEqual(review.review.on_fail(2, 2, "single", ws.findings_file.read_text()), "followups")

    def test_a_second_reviewers_blocker_after_a_long_first_reply_counts(self):
        first = "1. major naming\n" + "detail\n" * 200 + "REVIEW: FAIL\n"
        second = "1. blocker data loss\nREVIEW: FAIL\n"
        ws = reviewer(self, first + second, "pair", level=1)
        self.assertEqual(ws.st["verdict"], "fail")
        self.assertEqual(review.review.on_fail(1, 0, "pair", ws.findings_file.read_text()), "send_back")


class PairQuestions(unittest.TestCase):
    """FF-07: a pair review's question is the asking reviewer's own."""

    def asked(self, text):
        with patch.object(review.ask_phase.Ask, "write_part") as write:
            ws = reviewer(self, text, "pair")
        return ws.st["verdict"], write.call_args.args[2].strip()

    def test_each_order_routes_the_question_with_its_role(self):
        architect, po = question("architect", "Architecture?"), question("po", "Product?")
        self.assertEqual(self.asked(architect + po), ("ask:architect", "Architecture?"))
        self.assertEqual(self.asked(po + architect), ("ask:po", "Product?"))

    def test_the_drivers_two_replies_with_the_second_reviewer_mark_between(self):
        text = question("architect", "Architecture?") + gn.SECOND + "\n" + question("po", "Product?")
        self.assertEqual(self.asked(text), ("ask:architect", "Architecture?"))

    def test_a_question_beside_a_fail_goes_to_the_asking_role(self):
        fail = "1. blocker crash\nREVIEW: FAIL\n"
        self.assertEqual(self.asked(fail + question("po", "Product?")), ("ask:po", "Product?"))
        self.assertEqual(self.asked(question("po", "Product?") + fail), ("ask:po", "Product?"))

    def test_split_each_cuts_where_parse_each_does(self):
        text = "a\nREVIEW: PASS\n```\nREVIEW: FAIL\n```\nb\nREVIEW: FAIL\ntrailing\n"
        parts = contract.split_each(text, "reviewer")
        self.assertEqual([contract.parse(p, "reviewer").legacy.groups[0] for p in parts[:2]], ["PASS", "FAIL"])
        self.assertEqual(parts[2], "trailing")


class NoTestCommand(unittest.TestCase):
    """FF-05: without a Test command, or a run of it, nothing says the whole Test command passed."""

    def test_a_build_only_plan_never_tells_the_reviewer_the_test_command_passed(self):
        f = gn.GateNote()
        self.addCleanup(f.doCleanups)
        write = f.write

        def build_only(path, text):
            if path == "plans/f/commands.md":
                text = text.replace("Test: ", "Build: ")
            write(path, text)

        with patch.object(f, "write", build_only):
            f.plan((("01-a", "A", "—", ["Level: 2"]),))
            f.to_review()
            notes = gn.notes_of(f.prompt())
        self.assertNotIn("ran the whole Test command", notes)
        self.assertIn("no Test command", notes)

    def test_a_full_gate_that_ran_no_test_command_is_recorded_as_build_only(self):
        c = Mock(st={})
        build = gate.Outcome("Build", "build", 0, False, 1)
        test = gate.Outcome("Test", "test", 0, False, 2)
        buildchecks.record_gate(c, checks.GateResult(0, "gate: Test: misleading", [build]), False, "abc")
        self.assertEqual(c.st["gate_at"], "build abc")
        buildchecks.record_gate(c, checks.GateResult(0, "", [build, test]), False, "abc")
        self.assertEqual(c.st["gate_at"], "full abc")
        buildchecks.record_gate(c, checks.GateResult(1, "", [test]), False, "abc")
        self.assertEqual(c.st["gate_at"], "")
        buildchecks.record_gate(c, None, False, "abc")
        self.assertEqual(c.st["gate_at"], "")


if __name__ == "__main__":
    unittest.main()
