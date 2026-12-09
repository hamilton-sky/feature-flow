"""Story 6: a flow on which any path to done skips the floor is refused by `blocks validate`."""

import copy
import unittest

import dynflow_support as s


def floor_issues(result):
    return [issue for issue in result["issues"] if issue["message"].startswith("floor:")]


@s.requires_blocks
class FloorRefused(unittest.TestCase):
    # `feature-flow blocks validate` of a version 2 flow made from `blocks mode careful` with the `floor-guard`
    # step removed (its id removed from `tickets.inputs.steps`, and `footprint` made to need `ticket-gate`) exits 1
    # and prints JSON with `"valid": false` and an issue whose message starts with `floor:` and names `floor-guard`.
    def test_a_flow_without_the_floor_guard_is_refused(self):
        flow = s.mode_flow("careful")
        flow["steps"] = [step for step in flow["steps"] if step["id"] != "floor-guard"]
        s.step_of(flow, "tickets")["inputs"]["steps"].remove("floor-guard")
        s.step_of(flow, "footprint")["needs"] = ["ticket-gate"]
        code, result = s.validate(flow)
        self.assertEqual(code, 1, result)
        self.assertFalse(result["valid"])
        found = floor_issues(result)
        self.assertTrue(found, result)
        self.assertTrue(any("floor-guard" in issue["message"] for issue in found), found)

    # The same refusal for a `decide` without a `default` ...
    def test_a_decide_without_a_default_is_refused(self):
        flow = s.example_flow()
        code, result = s.validate(flow)
        self.assertEqual(code, 0, result)  # the example, with its default, is valid
        del s.step_of(flow, "next-move")["inputs"]["default"]
        code, result = s.validate(flow)
        self.assertEqual(code, 1, result)
        self.assertFalse(result["valid"])
        self.assertTrue(result["issues"])

    # ... a `decide` whose `by` is a role that may write (`ticket-builder`) ...
    def test_a_decide_by_a_role_that_may_write_is_refused(self):
        flow = s.example_flow()
        s.step_of(flow, "next-move")["inputs"]["by"] = "ticket-builder"
        code, result = s.validate(flow)
        self.assertEqual(code, 1, result)
        self.assertFalse(result["valid"])
        self.assertTrue(floor_issues(result), result)

    # ... an option that routes to `build` on a step without a bound ...
    def test_an_option_routing_to_build_without_a_bound_is_refused(self):
        flow = s.example_flow()
        del s.step_of(flow, "next-move")["inputs"]["max"]
        code, result = s.validate(flow)
        self.assertEqual(code, 1, result)
        self.assertFalse(result["valid"])
        self.assertTrue(floor_issues(result), result)

    # ... and a flow looser than its mode's template without an `unsafe` mark.
    def test_a_flow_looser_than_its_template_needs_an_unsafe_mark(self):
        flow = s.mode_flow("careful")
        flow["steps"] = [step for step in flow["steps"] if step["id"] != "done-when"]
        s.step_of(flow, "tickets")["inputs"]["steps"].remove("done-when")
        s.step_of(flow, "ticket-acceptance")["needs"] = ["footprint"]
        code, result = s.validate(flow)
        self.assertEqual(code, 1, result)
        self.assertFalse(result["valid"])
        self.assertTrue(floor_issues(result), result)
        marked = copy.deepcopy(flow)
        marked["unsafe"] = "The done-when check is covered by the acceptance tests."
        code, result = s.validate(marked)
        self.assertEqual(code, 0, result)
        self.assertFalse(floor_issues(result), result)

    # The five built-in mode templates, written as version 2 flows, validate with no floor issue, and `checks` for a
    # version 2 flow is `["schema", "local_graph", "floor"]`.
    def test_the_five_templates_as_version_2_flows_validate(self):
        for mode in ("fix", "small", "feature", "careful", "explore"):
            with self.subTest(mode=mode):
                code, result = s.validate(s.mode_flow(mode))
                self.assertEqual(code, 0, result)
                self.assertTrue(result["valid"], result)
                self.assertEqual(result["checks"], ["schema", "local_graph", "floor"])
                self.assertEqual(floor_issues(result), [])

    def test_the_spec_example_flow_validates(self):
        code, result = s.validate(s.example_flow())
        self.assertEqual(code, 0, result)
        self.assertTrue(result["valid"], result)


if __name__ == "__main__":
    unittest.main()
