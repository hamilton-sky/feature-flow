"""Story 3: a flow adds a consult before review."""

import unittest

from ffsupport import add_ticket_step, drive, mode_flow_v3, named, new_session, scaffold, step

ONE = (("01-a", "A", "—", ["Level: 2"]),)


def with_consult(test, role="architect"):
    flow = mode_flow_v3(test, "careful")
    consult = named(scaffold(test, "consult"), "consult-before-review", role=role,
                    question="Is the module boundary of this ticket right?")
    flow = add_ticket_step(flow, consult, before="ticket-review")
    test.assertIn("ticket-review", step(flow, "tickets")["inputs"]["steps"])
    return flow


class ConsultBeforeReview(unittest.TestCase):
    # - [ ] A version 3 `flow.json` with a `consult` step before `ticket-review` in the ticket's steps makes `next`
    #       print an `ASK` line for the named role after the ticket's checks pass and before its `REVIEW` line;
    #       recording the answer continues to the review.
    def test_next_prints_an_ask_line_for_the_role_after_the_checks_and_before_the_review(self):
        s = new_session(self, "careful", flow=with_consult(self), plan=ONE, acceptance=False)
        out = s.start()
        self.assertTrue(out.startswith("OK "), out)
        played = drive(s, done_from=1)
        kinds = played.kinds()
        self.assertEqual(kinds[:3], ["BUILD", "ASK", "REVIEW"], played.lines)
        ask = played.lines[1].split()
        self.assertEqual(ask[:4], ["ASK", "architect", "plans/f/tasks/01-a.md", "01"], played.lines[1])
        timeline = played.timeline
        passed = played.index("LOG GATE-PASS*")
        guard = played.index("LOG GUARD-PASS*")
        asked = played.index("LINE ASK*")
        reviewed = played.index("LINE REVIEW*")
        self.assertTrue(0 <= passed < asked < reviewed and 0 <= guard < asked, timeline)
        self.assertEqual(kinds.count("ASK"), 1, "the answer was recorded, so the consult is not asked again")
        self.assertTrue(played.lines[-1].startswith("DONE"), played.lines)

    def test_the_consult_step_is_logged_where_it_ran(self):
        s = new_session(self, "careful", flow=with_consult(self), plan=ONE, acceptance=False)
        self.assertTrue(s.start().startswith("OK "))
        played = drive(s, done_from=1)
        mark = played.index("LOG BLOCK-STEP consult-before-review*")
        self.assertTrue(0 <= mark < played.index("LINE REVIEW*"), played.timeline)

    # - [ ] A document without that step prints no `ASK` line there (the agent-raised ask of today still works).
    def test_a_document_without_the_consult_prints_no_ask_line(self):
        s = new_session(self, "careful", flow=mode_flow_v3(self, "careful"), plan=ONE, acceptance=False)
        out = s.start()
        self.assertTrue(out.startswith("OK "), out)
        played = drive(s, done_from=1)
        self.assertNotIn("ASK", played.kinds())
        self.assertEqual(played.kinds()[:2], ["BUILD", "REVIEW"], played.lines)
        self.assertTrue(played.lines[-1].startswith("DONE"), played.lines)


if __name__ == "__main__":
    unittest.main()
