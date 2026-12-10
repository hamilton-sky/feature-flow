"""Story 2: a flow moves the tester."""

import json
import unittest

from ffsupport import (ALWAYS_PASSES, PASSES_WHEN_BUILT, drive, drop_step, mode_flow_v3, new_session, step, deep,
                       log_events)


def careful(test, after=None):
    flow = mode_flow_v3(test, "careful")
    tester = step(flow, "tester")
    test.assertIsNotNone(tester, "mode_flow_v3('careful') has no tester step")
    if after:
        tester["inputs"]["after_ticket"] = after
    return flow


class MovedTester(unittest.TestCase):
    # - [ ] A version 3 `flow.json` whose `tester` step has `after_ticket: "01"` hands out no `TEST` line before
    #       ticket 01 is resolved, and hands it out after it, before ticket 02's `BUILD`.
    def test_a_tester_after_ticket_01_comes_after_ticket_01_and_before_ticket_02(self):
        s = new_session(self, "careful", flow=careful(self, "01"))
        out = s.start()
        self.assertTrue(out.startswith("OK "), out)
        played = drive(s, done_from=2)
        kinds = played.kinds()
        self.assertIn("TEST", kinds, played.lines)
        build_1 = next(i for i, line in enumerate(played.lines) if line.startswith("BUILD plans/f/tasks/01-a.md"))
        build_2 = next(i for i, line in enumerate(played.lines) if line.startswith("BUILD plans/f/tasks/02-b.md"))
        test_at = kinds.index("TEST")
        self.assertLess(build_1, test_at, "a TEST line came before ticket 01 was built: %s" % played.lines)
        self.assertLess(test_at, build_2, "the TEST line did not come before ticket 02's BUILD: %s" % played.lines)
        self.assertEqual(kinds.count("TEST"), 1)
        self.assertTrue(played.lines[-1].startswith("DONE"), played.lines)

    # - [ ] Without `after_ticket` the `TEST` line comes before the first ticket, as today.
    def test_without_after_ticket_the_test_line_comes_before_the_first_ticket(self):
        s = new_session(self, "careful", flow=careful(self))
        out = s.start()
        self.assertTrue(out.startswith("OK "), out)
        played = drive(s, done_from=1)
        self.assertEqual(played.kinds()[:2], ["TEST", "BUILD"], played.lines)
        self.assertEqual(played.kinds().count("TEST"), 1)

    # - [ ] The log shows `BLOCK-STEP tester` where the tester was handed out ...
    def test_the_log_shows_block_step_tester_where_the_tester_was_handed_out(self):
        s = new_session(self, "careful", flow=careful(self, "01"))
        self.assertTrue(s.start().startswith("OK "))
        played = drive(s, done_from=2)
        mark = played.index("LOG BLOCK-STEP tester*")
        self.assertGreaterEqual(mark, 0, played.timeline)
        build_1 = played.index("LINE BUILD plans/f/tasks/01-a.md*")
        build_2 = played.index("LINE BUILD plans/f/tasks/02-b.md*")
        test_line = played.index("LINE TEST*")
        self.assertTrue(build_1 < mark < build_2, played.timeline)
        previous_line = max(i for i, entry in enumerate(played.timeline[:test_line]) if entry.startswith("LINE "))
        self.assertTrue(previous_line < mark < test_line,
                        "BLOCK-STEP tester was not logged by the `next` that handed out the TEST line")

    # - [ ] ... and no `BLOCK-STEP tester` line in a run whose document has no `tester` step.
    def test_no_block_step_tester_when_the_document_has_no_tester_step(self):
        flow = drop_step(mode_flow_v3(self, "careful"), "tester")
        s = new_session(self, "careful", flow=flow, acceptance=False)
        self.assertTrue(s.start().startswith("OK "))
        played = drive(s, done_from=1)
        events = [text for _, text in log_events(s)]
        self.assertTrue(played.lines[-1].startswith("DONE"), played.lines)
        self.assertTrue(any(text.startswith("BLOCK-STEP build") for text in events), events)  # the log is not empty
        self.assertFalse([text for text in events if text.startswith("BLOCK-STEP tester")], events)
        self.assertNotIn("TEST", played.kinds())


if __name__ == "__main__":
    unittest.main()
