"""Story 2: facts send a ticket to an extra review (a `when` `touches` at `after_review`)."""

import re
import unittest

import dynflow_support as s

T1, T2 = "plans/f/tasks/01-a.md", "plans/f/tasks/02-b.md"


def auth_run(test):
    flow = s.flow_with([s.AUTH_TOUCH, s.SECURITY_REVIEW])
    return s.Run(test, flow=flow)


def reviews_of(run, rel):
    return [line for line in run.nexts if line.startswith("REVIEW %s " % rel)]


@s.requires_blocks
class FactsSendToExtraReview(unittest.TestCase):
    # With the example flow ... a ticket whose build changes a file under `src/auth/` gets one more
    # `REVIEW <ticket> <NN> <sha>` line after its normal reviews pass, and `prompt` for that review names the
    # security specialty's focus topics.
    def test_touching_src_auth_adds_one_more_review_with_the_security_focus(self):
        run = auth_run(self)
        run.start()
        code, out = run.next(0)
        self.assertTrue(out.startswith("BUILD %s " % T1), out)
        run.build(T1, {"src/auth/login.py": "def login():\n    return True\n"})
        for _ in range(2):  # the normal reviews of the careful template
            code, out = run.next(0)
            self.assertTrue(out.startswith("REVIEW %s 01 " % T1), out)
            self.assertNotIn("Specialty focus: security", run.prompt()[1])
            self.assertEqual(run.verdict(s.PASS)[0], 0)
        code, out = run.next(0)
        self.assertRegex(out, r"^REVIEW %s 01 [0-9a-f]{40}$" % re.escape(T1))
        self.assertEqual(len(reviews_of(run, T1)), 3)
        self.assertIn("Specialty focus: security", run.prompt()[1])
        self.assertEqual(run.verdict(s.PASS)[0], 0)
        code, out = run.next(0)
        self.assertTrue(out.startswith("BUILD %s " % T2), out)

    # A ticket whose diff does not touch `src/auth/` passes after its normal reviews, with no extra `REVIEW` line.
    def test_not_touching_src_auth_has_no_extra_review(self):
        run = auth_run(self)
        run.start()
        lines, out = run.pass_ticket(T1, {"src/other/util.py": "x = 1\n"})
        self.assertEqual(len(lines), 2, lines)
        self.assertTrue(out.startswith("BUILD %s " % T2), out)

    # Both outcomes are recorded as routes: the run's log has the event `BLOCK-ROUTE auth-touch then script` on
    # the first ticket's line and `BLOCK-ROUTE auth-touch none script` on the second's.
    def test_both_outcomes_are_logged_as_routes(self):
        run = auth_run(self)
        run.start()
        run.pass_ticket(T1, {"src/auth/login.py": "def login():\n    return True\n"})
        run.pass_ticket(T2, {"src/other/util.py": "x = 1\n"})
        self.assertTrue(run.has_event("BLOCK-ROUTE auth-touch then script", "01"), run.log())
        self.assertTrue(run.has_event("BLOCK-ROUTE auth-touch none script", "02"), run.log())

    # A FAIL verdict from the extra review sends the ticket back to build (its `on_fail` is `build`), counted as a
    # rework round.
    def test_a_failed_extra_review_sends_the_ticket_back_to_build(self):
        run = auth_run(self)
        run.start()
        run.next(0)
        run.build(T1, {"src/auth/login.py": "def login():\n    return True\n"})
        for _ in range(2):
            run.next(0)
            run.verdict(s.PASS)
        code, out = run.next(0)
        self.assertTrue(out.startswith("REVIEW %s " % T1), out)
        self.assertIn("Specialty focus: security", run.prompt()[1])
        self.assertEqual(run.verdict(s.FAIL)[0], 0)
        code, out = run.next(0)
        self.assertTrue(out.startswith("BUILD %s " % T1), out)
        self.assertTrue(any(text.startswith("VERDICT-FAIL") for _, text in run.log_events()), run.log())


if __name__ == "__main__":
    unittest.main()
