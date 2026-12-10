"""The edge cases table of spec.md, for the rows a caller can see through the CLI and a scripted session."""

import unittest

from ffsupport import (ALWAYS_PASSES, add_ticket_step, deep, drive, drop_step, mode_flow_v3, named, new_session,
                       scaffold, step, validate)

ONE = (("01-a", "A", "—", ["Level: 2"]),)


class EdgeCases(unittest.TestCase):
    # | `tester` with `after_ticket` naming an unknown ticket | admission stops:
    #   `Block Flow step <id> names unknown ticket <NN>` |
    def test_a_tester_after_an_unknown_ticket_stops_admission(self):
        flow = mode_flow_v3(self, "careful")
        step(flow, "tester")["inputs"]["after_ticket"] = "07"
        s = new_session(self, "careful", flow=flow)
        rc, out = s.call("start")
        self.assertEqual(rc, 1, out)
        self.assertIn("Block Flow step tester names unknown ticket 07", out)

    # | Tester after ticket 1 and the acceptance tests already pass | still reworked: "each test must fail now" holds
    #   while an open ticket remains |
    def test_tests_that_already_pass_are_reworked_while_a_ticket_is_open(self):
        flow = mode_flow_v3(self, "careful")
        step(flow, "tester")["inputs"]["after_ticket"] = "01"
        s = new_session(self, "careful", flow=flow)
        self.assertTrue(s.start().startswith("OK "))
        played = drive(s, done_from=2, until="TEST")
        self.assertTrue(played.lines[-1].startswith("TEST"), played.lines)
        s.write("plans/f/acceptance/check.py", ALWAYS_PASSES)
        s.repo.commit("test(f): acceptance tests")
        rc, out = s.call("next")
        self.assertTrue(out.startswith("TEST "), "tests that cannot fail were not sent back: %r" % out)
        self.assertNotIn("TEST-WRITTEN", s.repo.log())

    #   ... it is waived when the tester runs after the last ticket |
    def test_tests_that_already_pass_are_accepted_after_the_last_ticket(self):
        flow = mode_flow_v3(self, "careful")
        step(flow, "tester")["inputs"]["after_ticket"] = "02"
        s = new_session(self, "careful", flow=flow)
        self.assertTrue(s.start().startswith("OK "))
        played = drive(s, done_from=1, until="TEST")
        self.assertTrue(played.lines[-1].startswith("TEST"), played.lines)
        s.write("plans/f/acceptance/check.py", ALWAYS_PASSES)
        s.repo.commit("test(f): acceptance tests")
        rc, out = s.call("next")
        self.assertFalse(out.startswith("TEST "), out)
        self.assertIn("TEST-WRITTEN", s.repo.log())

    # | Plan has no Acceptance command | `tester`, `acceptance_run` and their fix tickets are skipped, nothing
    #   logged, as today |
    def test_no_acceptance_command_skips_the_tester_and_the_acceptance_run(self):
        s = new_session(self, "careful", flow=mode_flow_v3(self, "careful"), acceptance=False)
        self.assertTrue(s.start().startswith("OK "))
        played = drive(s, done_from=1)
        self.assertNotIn("TEST", played.kinds())
        log = s.repo.log()
        for event in ("TEST", "ACCEPT-PASS", "ACCEPT-FAIL", "BLOCK-STEP tester", "BLOCK-STEP acceptance-run",
                      "BLOCK-STEP acceptance-fixes"):
            self.assertNotIn("," + event, log)
        self.assertTrue(played.lines[-1].startswith("DONE"), played.lines)

    # | `acceptance-run` placed before a ticket loop that still has open tickets | validation refuses: it needs
    #   `tickets` |
    def test_an_acceptance_run_before_the_ticket_loop_is_refused(self):
        flow = mode_flow_v3(self, "careful")
        run = step(flow, "acceptance-run")
        run["needs"] = [n for n in run.get("needs", []) if n != "tickets"]
        tickets = step(flow, "tickets")
        tickets["needs"] = list(tickets.get("needs", [])) + ["acceptance-run"]
        rc, result = validate(self, flow)
        self.assertEqual(rc, 1, result)
        self.assertIn("acceptance-run", str(result["issues"]))

    # | Two `tester` steps, or a `tickets` step missing | validation refuses with the step's path |
    def test_two_tester_steps_are_refused(self):
        flow = mode_flow_v3(self, "careful")
        second = deep(step(flow, "tester"))
        second["id"] = "tester-again"
        flow["steps"].append(second)
        rc, result = validate(self, flow)
        self.assertEqual(rc, 1, result)
        self.assertTrue(result["issues"] and all(issue["path"] for issue in result["issues"]), result)

    def test_a_missing_tickets_step_is_refused(self):
        rc, result = validate(self, drop_step(mode_flow_v3(self, "careful"), "tickets"))
        self.assertEqual(rc, 1, result)
        self.assertTrue(result["issues"] and all(issue["path"] for issue in result["issues"]), result)

    # | A version 3 flow whose `flow` mode differs from commands.md's | same stop as today (`must match the
    #   approved mode`) |
    def test_a_flow_of_another_mode_than_commands_md_stops(self):
        s = new_session(self, "careful", flow=mode_flow_v3(self, "feature"), plan=ONE)
        rc, out = s.call("start")
        self.assertEqual(rc, 1, out)
        self.assertIn("must match the approved mode", out)

    # | A flow moves `floor-guard` after `ticket-review` or drops it | validation `floor` issue; admission stops |
    def test_dropping_the_floor_guard_is_a_floor_issue_and_admission_stops(self):
        flow = drop_step(mode_flow_v3(self, "careful"), "floor-guard")
        rc, result = validate(self, flow)
        self.assertEqual(rc, 1)
        self.assertIn("floor", [issue["code"] for issue in result["issues"]])
        s = new_session(self, "careful", flow=flow, plan=ONE)
        rc, out = s.call("start")
        self.assertEqual(rc, 1, out)
        self.assertTrue(out.startswith("STOP"), out)

    # | A `scout` step in `small` mode (scouts off by default) | the step is in the document but its `enabled` input
    #   is `"by-mode"`, resolved by the mode's settings as today |
    def test_the_small_template_scout_steps_are_resolved_by_the_mode(self):
        flow = mode_flow_v3(self, "small")
        scouts = [s for s in flow["steps"] if s["type"] == "scout"]
        self.assertTrue(scouts, "mode_flow_v3('small') has no scout step")
        for scout in scouts:
            self.assertEqual(scout["inputs"]["enabled"], "by-mode")
        s = new_session(self, "small", flow=flow, plan=ONE, acceptance=False)
        self.assertTrue(s.start().startswith("OK "))
        played = drive(s, done_from=1)
        self.assertNotIn("SCOUT", played.kinds())  # scouts are off in small mode, as today


if __name__ == "__main__":
    unittest.main()
