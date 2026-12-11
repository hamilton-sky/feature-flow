"""Story 4: the acceptance run is a block."""

import unittest

from ffsupport import (add_ticket_step, drive, log_events, mode_flow_v3, named, new_session, scaffold, step)

ONE = (("01-a", "A", "—", ["Level: 2"]),)


class AcceptanceRunBlock(unittest.TestCase):
    # - [ ] The template's `acceptance-run` step runs the plan's Acceptance command once every ticket is resolved,
    #       logs `ACCEPT-PASS` or `ACCEPT-FAIL` as today ...
    def test_the_acceptance_run_runs_once_every_ticket_is_resolved_and_logs_the_result(self):
        s = new_session(self, "careful", flow=mode_flow_v3(self, "careful"))
        self.assertTrue(s.start().startswith("OK "))
        played = drive(s, done_from=1)
        self.assertTrue(played.lines[-1].startswith("DONE"), played.lines)
        last_build = max(i for i, entry in enumerate(played.timeline) if entry.startswith("LINE BUILD"))
        block = played.index("LOG BLOCK-STEP acceptance-run*")
        passed = played.index("LOG ACCEPT-PASS*")
        self.assertTrue(last_build < block < passed, played.timeline)
        self.assertEqual(len([t for _, t in log_events(s) if t.startswith("ACCEPT-PASS")]), 1)

    # - [ ] ... and on failure the `acceptance-fixes` step (a `fix_tickets` block) writes the fix ticket
    #       `NN-acceptance-fixes-R.md` as today.
    def test_a_failing_acceptance_run_writes_the_fix_ticket(self):
        s = new_session(self, "small", flow=mode_flow_v3(self, "small"), plan=ONE)
        self.assertTrue(s.start().startswith("OK "))
        played = drive(s, done_from=99, lone=False, until="BUILD plans/f/tasks/02-acceptance-fixes-1.md")
        self.assertTrue(played.lines[-1].startswith("BUILD plans/f/tasks/02-acceptance-fixes-1.md"), played.lines)
        self.assertTrue((s.dir / "plans/f/tasks/02-acceptance-fixes-1.md").is_file())
        fail = played.index("LOG ACCEPT-FAIL*")
        self.assertTrue(0 <= played.index("LOG BLOCK-STEP acceptance-run*") < fail, played.timeline)
        self.assertTrue(0 <= played.index("LOG BLOCK-STEP acceptance-fixes*"), played.timeline)

    # - [ ] A flow that moves the `acceptance-run` step to before the feature review (or after a consult) runs it
    #       there; the log shows `BLOCK-STEP acceptance-run` at that point.
    def test_an_acceptance_run_placed_before_the_feature_review_runs_there(self):
        flow = mode_flow_v3(self, "feature")
        run, review = step(flow, "acceptance-run"), step(flow, "feature-review")
        self.assertTrue(run and review, "mode_flow_v3('feature') lacks acceptance-run or feature-review")
        run["needs"] = ["remainder-checkpoint"] if step(flow, "remainder-checkpoint") else ["tickets"]
        review["needs"] = ["acceptance-run"]
        s = new_session(self, "feature", flow=flow, plan=ONE)
        self.assertTrue(s.start().startswith("OK "))
        played = drive(s, done_from=1)
        self.assertTrue(played.lines[-1].startswith("DONE"), played.lines)
        feature_review = max(i for i, entry in enumerate(played.timeline) if entry.startswith("LINE REVIEW plans/f all"))
        block = played.index("LOG BLOCK-STEP acceptance-run*")
        self.assertTrue(0 <= block < played.index("LOG ACCEPT-PASS*") < feature_review, played.timeline)

    # - [ ] A flow that moves the `acceptance-run` step to before the feature review (or after a consult) runs it
    #       there: the acceptance run comes after a ticket's consult has been answered.
    def test_an_acceptance_run_placed_after_a_consult_runs_after_the_answer(self):
        flow = mode_flow_v3(self, "careful")
        consult = named(scaffold(self, "consult"), "consult-po", role="po",
                        question="Does the finished feature match what the spec means?")
        flow = add_ticket_step(flow, consult, before="ticket-review")
        s = new_session(self, "careful", flow=flow, plan=ONE)
        self.assertTrue(s.start().startswith("OK "))
        played = drive(s, done_from=1)
        asked = played.index("LINE ASK po*")
        block = played.index("LOG BLOCK-STEP acceptance-run*")
        self.assertTrue(0 <= asked < block < played.index("LOG ACCEPT-PASS*"), played.timeline)

    # - [ ] A plan with no Acceptance command skips the block and prints no `BLOCK-STEP` line for it.
    def test_no_acceptance_command_means_no_block_step_for_the_acceptance_run(self):
        s = new_session(self, "careful", flow=mode_flow_v3(self, "careful"), plan=ONE, acceptance=False)
        self.assertTrue(s.start().startswith("OK "))
        played = drive(s, done_from=1)
        events = [text for _, text in log_events(s)]
        self.assertTrue(played.lines[-1].startswith("DONE"), played.lines)
        self.assertTrue(any(text.startswith("BLOCK-STEP build") for text in events), events)
        self.assertFalse([t for t in events if t.startswith("BLOCK-STEP acceptance-run")], events)
        self.assertFalse([t for t in events if t.startswith("BLOCK-STEP tester")], events)
        self.assertFalse([t for t in events if t.startswith("ACCEPT-")], events)


if __name__ == "__main__":
    unittest.main()
