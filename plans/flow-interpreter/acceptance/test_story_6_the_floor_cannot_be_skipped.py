"""Story 6: the floor cannot be skipped."""

import json
import unittest

from ffsupport import (add_ticket_step, drop_step, mode_flow_v3, move_ticket_step, named, new_session, scaffold, step,
                       validate)

ONE = (("01-a", "A", "—", ["Level: 2"]),)


def ratchet(test, new, mode="careful"):
    try:
        from feature_flow.plan.block_ratchet import classify
    except ImportError as err:  # pragma: no cover
        test.fail(str(err))
    return classify(mode_flow_v3(test, mode), new)


class FloorValidation(unittest.TestCase):
    def refused(self, flow, name):
        rc, result = validate(self, flow)
        self.assertEqual(rc, 1, result)
        self.assertFalse(result["valid"])
        floor = [i for i in result["issues"] if i["code"] == "floor"]
        self.assertTrue(floor, result)
        self.assertIn(name, json.dumps(floor))

    # - [ ] `feature-flow blocks validate` exits 1 for a version 3 flow that removes `floor-guard` ... naming the step.
    def test_validate_refuses_a_flow_that_removes_the_floor_guard(self):
        self.refused(drop_step(mode_flow_v3(self, "careful"), "floor-guard"), "floor-guard")

    # - [ ] ... or moves it after `ticket-review` ...
    def test_validate_refuses_a_flow_that_moves_the_floor_guard_after_the_review(self):
        flow = move_ticket_step(mode_flow_v3(self, "careful"), "floor-guard", after="ticket-review")
        self.refused(flow, "floor-guard")

    def test_validate_refuses_a_flow_that_removes_the_footprint_or_the_test_first_check(self):
        for name in ("footprint", "test-first"):
            with self.subTest(step=name):
                self.refused(drop_step(mode_flow_v3(self, "careful"), name), name)

    def test_validate_accepts_each_unchanged_template(self):
        for mode in ("fix", "small", "feature", "careful", "explore"):
            with self.subTest(mode=mode):
                rc, result = validate(self, mode_flow_v3(self, mode))
                self.assertEqual((rc, result["valid"], result["issues"]), (0, True, []))


class RatchetClasses(unittest.TestCase):
    # - [ ] The ratchet sorts a version 3 change against the mode's template: moving a gate or check earlier ... is
    #       `stricter`
    def test_moving_a_check_earlier_is_stricter(self):
        flow = move_ticket_step(mode_flow_v3(self, "careful"), "done-when", before="footprint")
        self.assertEqual(ratchet(self, flow)["class"], "stricter", ratchet(self, flow))

    # - [ ] ... or appending a registered check, a read-only consult or a scout, is `stricter`
    def test_appending_a_registered_check_is_stricter(self):
        check = named(scaffold(self, "run_check"), "extra-check")
        flow = add_ticket_step(mode_flow_v3(self, "careful"), check, before="ticket-review")
        self.assertEqual(ratchet(self, flow)["class"], "stricter", ratchet(self, flow))

    def test_appending_a_read_only_consult_is_stricter(self):
        consult = named(scaffold(self, "consult"), "extra-consult", role="architect", question="Is this sound?")
        flow = add_ticket_step(mode_flow_v3(self, "careful"), consult, before="ticket-review")
        self.assertEqual(ratchet(self, flow)["class"], "stricter", ratchet(self, flow))

    def test_appending_a_scout_is_stricter(self):
        scout = named(scaffold(self, "scout"), "extra-scout", phase="review", enabled=True)
        flow = add_ticket_step(mode_flow_v3(self, "careful"), scout, before="ticket-review")
        self.assertEqual(ratchet(self, flow)["class"], "stricter", ratchet(self, flow))

    # - [ ] ... moving the tester is `scope`
    def test_moving_the_tester_is_scope(self):
        flow = mode_flow_v3(self, "careful")
        step(flow, "tester")["inputs"]["after_ticket"] = "01"
        self.assertEqual(ratchet(self, flow)["class"], "scope", ratchet(self, flow))

    # - [ ] ... moving a template agent step or a gate later is `looser`
    def test_moving_a_gate_later_is_looser(self):
        flow = move_ticket_step(mode_flow_v3(self, "careful"), "ticket-gate", after="done-when")
        self.assertEqual(ratchet(self, flow)["class"], "looser", ratchet(self, flow))

    # - [ ] ... removing or reordering a floor step, or adding an agent step that may write, is `forbidden`
    def test_removing_a_floor_step_is_forbidden(self):
        self.assertEqual(ratchet(self, drop_step(mode_flow_v3(self, "careful"), "floor-guard"))["class"], "forbidden")

    def test_reordering_a_floor_step_is_forbidden(self):
        flow = move_ticket_step(mode_flow_v3(self, "careful"), "floor-guard", after="footprint")
        self.assertEqual(ratchet(self, flow)["class"], "forbidden", ratchet(self, flow))

    def test_adding_an_agent_step_that_may_write_is_forbidden(self):
        self.assertEqual(ratchet(self, writer_flow(self))["class"], "forbidden")

    def test_an_unchanged_template_has_no_class_against_itself(self):
        self.assertEqual(ratchet(self, mode_flow_v3(self, "careful")), {"class": "none", "changes": []})


def writer_flow(test):
    agent = named(scaffold(test, "agent"), "extra-writer", role="ticket-builder", access="workspace")
    return add_ticket_step(mode_flow_v3(test, "careful"), agent, before="ticket-review")


class Admission(unittest.TestCase):
    def start(self, flow):
        s = new_session(self, "careful", flow=flow, plan=ONE, acceptance=False)
        return s.call("start")

    # - [ ] A version 3 flow is admitted at `start` only when validation passes and its ratchet class against the
    #       mode template is not `forbidden`.
    def test_start_admits_a_flow_that_validates_and_is_stricter(self):
        flow = add_ticket_step(mode_flow_v3(self, "careful"), named(scaffold(self, "scout"), "extra-scout", phase="review", enabled=True),
                               before="ticket-review")
        rc, out = self.start(flow)
        self.assertEqual(rc, 0, out)
        self.assertTrue(out.startswith("OK "), out)

    def test_start_admits_a_looser_flow(self):
        flow = move_ticket_step(mode_flow_v3(self, "careful"), "ticket-gate", after="done-when")
        rc, out = self.start(flow)
        self.assertEqual(rc, 0, out)
        self.assertTrue(out.startswith("OK "), out)

    def test_start_stops_on_a_flow_that_fails_validation(self):
        rc, out = self.start(drop_step(mode_flow_v3(self, "careful"), "floor-guard"))
        self.assertEqual(rc, 1, out)
        self.assertTrue(out.startswith("STOP"), out)
        self.assertNotIn("OK ", out)

    def test_start_stops_on_a_flow_whose_class_is_forbidden(self):
        flow = writer_flow(self)
        rc, result = validate(self, flow)
        self.assertEqual((rc, result["valid"]), (0, True), result)  # it validates; the ratchet refuses it
        rc, out = self.start(flow)
        self.assertEqual(rc, 1, out)
        self.assertTrue(out.startswith("STOP"), out)


if __name__ == "__main__":
    unittest.main()
