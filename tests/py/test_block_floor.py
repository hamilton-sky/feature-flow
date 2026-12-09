"""The floor layer of the validator: version 2 flows keep the floor on every path to done."""

import copy
import sys
import unittest
from importlib.util import find_spec

from helpers import ROOT

sys.path.insert(0, str(ROOT))
from feature_flow.plan import block_catalog as catalog
from feature_flow.plan import block_floor
from feature_flow.plan.block_modes import mode_flow

MODES = ("fix", "small", "feature", "careful", "explore")

AUTH_TOUCH = {"id": "auth-touch", "type": "when", "version": 2, "at": "after_review",
              "inputs": {"condition": {"touches": "src/auth/"}, "then": ["security-review"]},
              "reason": "Sign-in code gets a security review even at level 2."}
SECURITY_REVIEW = {"id": "security-review", "type": "review", "version": 2,
                   "inputs": {"reviewers": 1, "rounds": 2, "on_fail": "build", "scope": "ticket",
                              "specialty": "security"},
                   "reason": "Probe the sign-in change as a hostile caller."}
TWICE_FAILED = {"id": "twice-failed", "type": "when", "version": 2, "at": "on_fail",
                "inputs": {"condition": {"failures": {"at_least": 2}}, "then": ["next-move"]},
                "reason": "Two failed rounds usually mean the plan, not the code."}
NEXT_MOVE = {"id": "next-move", "type": "decide", "version": 2,
             "inputs": {"by": "flow-architect", "question": "This ticket failed twice. What next?",
                        "options": [{"id": "rebuild", "label": "Build again with the findings", "then": ["build"]},
                                    {"id": "consult", "label": "Ask the product owner first",
                                     "then": ["ask-po", "build"]},
                                    {"id": "halt", "label": "Stop for the user", "then": ["stop"]}],
                        "default": "halt", "max": 1},
            "reason": "A fresh architect reads the findings and picks the cheapest way on."}
ASK_PO = {"id": "ask-po", "type": "agent", "version": 1, "inputs": {"role": "flow-po", "access": "read"},
          "reason": "Ask the product owner whether the ticket's behaviour is what the spec means."}


def version2(mode):
    flow = mode_flow(mode)
    flow["version"] = 2
    return flow


def step_of(flow, ident):
    return next(item for item in flow["steps"] if item["id"] == ident)


def remove(flow, ident):
    flow["steps"] = [item for item in flow["steps"] if item["id"] != ident]
    step_of(flow, "tickets")["inputs"]["steps"].remove(ident)


def spec_example():
    flow = version2("careful")
    flow["steps"] += [copy.deepcopy(item) for item in (AUTH_TOUCH, SECURITY_REVIEW, TWICE_FAILED, NEXT_MOVE, ASK_PO)]
    step_of(flow, "tickets")["inputs"]["steps"] += ["auth-touch", "twice-failed"]
    return flow


def floor_messages(result):
    return [item["message"] for item in result["issues"] if item["code"] == "floor"]


class FloorRules(unittest.TestCase):
    def issues(self, flow):
        found = block_floor.check(flow)
        for item in found:
            self.assertEqual(item["code"], "floor")
            self.assertTrue(item["message"].startswith("floor: "), item)
            self.assertTrue(item["path"].startswith("$"), item)
        return [item["message"] for item in found]

    def test_the_five_templates_keep_the_floor(self):
        for mode in MODES:
            with self.subTest(mode=mode):
                self.assertEqual(self.issues(version2(mode)), [])

    def test_the_spec_example_keeps_the_floor(self):
        self.assertEqual(self.issues(spec_example()), [])

    def test_explore_builds_nothing_so_it_has_no_ticket_floor(self):
        flow = version2("explore")
        self.assertFalse([item for item in flow["steps"] if item["type"] == "for_each_ticket"])
        self.assertEqual(self.issues(flow), [])

    def test_a_missing_floor_guard_is_named(self):
        flow = version2("careful")
        remove(flow, "floor-guard")
        step_of(flow, "footprint")["needs"] = ["ticket-gate"]
        messages = self.issues(flow)
        self.assertTrue(any("floor-guard" in text for text in messages), messages)

    def test_each_missing_ticket_check_is_named(self):
        for name in ("footprint", "test-first"):
            with self.subTest(name=name):
                flow = version2("careful")
                after = step_of(flow, name).get("needs", [])
                for item in flow["steps"]:
                    if name in item.get("needs", []):
                        item["needs"] = [other for other in item["needs"] if other != name] + after
                remove(flow, name)
                self.assertTrue(any(name in text for text in self.issues(flow)))

    def test_a_check_that_runs_before_the_build_does_not_count(self):
        flow = version2("careful")
        step_of(flow, "floor-guard")["needs"] = []
        step_of(flow, "ticket-gate")["needs"] = ["floor-guard"]
        step_of(flow, "footprint")["needs"] = ["floor-guard"]
        self.assertTrue(any("floor-guard" in text for text in self.issues(flow)))

    def test_a_flow_without_a_review_or_a_test_gate_or_acceptance_is_refused(self):
        flow = version2("careful")
        remove(flow, "ticket-review")
        flow["steps"] = [item for item in flow["steps"] if item["id"] != "feature-review"]
        self.assertTrue(any("review" in text for text in self.issues(flow)))

        flow = version2("careful")
        for ident in ("base-gate", "ticket-gate"):
            step_of(flow, ident)["inputs"]["commands"] = ["Build", "Lint"]
        self.assertTrue(any("Test" in text for text in self.issues(flow)))

        flow = version2("careful")
        step_of(flow, "ticket-acceptance")["inputs"]["check_id"] = "done-when"
        self.assertTrue(any("ticket-acceptance" in text for text in self.issues(flow)))

    def test_a_route_to_stop_ends_a_path_without_breaking_the_floor(self):
        flow = spec_example()
        # the halt option stops the ticket's path: only the other options reach done
        self.assertEqual(self.issues(flow), [])

    def test_a_branch_that_skips_the_floor_is_refused(self):
        flow = version2("careful")
        skip = {"id": "skip-guard", "type": "when", "version": 2, "at": "before_build",
                "inputs": {"condition": {"level": 1}, "then": ["floor-guard"]}, "reason": "test"}
        flow["steps"].append(skip)
        tickets = step_of(flow, "tickets")["inputs"]["steps"]
        tickets[tickets.index("floor-guard")] = "skip-guard"
        step_of(flow, "floor-guard")["needs"] = []
        step_of(flow, "footprint")["needs"] = ["ticket-gate"]
        messages = self.issues(flow)
        self.assertTrue(any("floor-guard" in text for text in messages), messages)

    def test_a_decide_without_a_default_is_refused(self):
        flow = spec_example()
        del step_of(flow, "next-move")["inputs"]["default"]
        messages = self.issues(flow)
        self.assertTrue(any("next-move" in text and "default" in text for text in messages), messages)

    def test_a_default_that_is_not_an_option_is_refused(self):
        flow = spec_example()
        step_of(flow, "next-move")["inputs"]["default"] = "nowhere"
        self.assertTrue(any("default" in text for text in self.issues(flow)))

    def test_a_decide_by_a_role_that_may_write_is_refused(self):
        flow = spec_example()
        step_of(flow, "next-move")["inputs"]["by"] = "ticket-builder"
        messages = self.issues(flow)
        self.assertTrue(any("ticket-builder" in text for text in messages), messages)

    def test_an_option_that_routes_to_build_needs_max(self):
        flow = spec_example()
        del step_of(flow, "next-move")["inputs"]["max"]
        messages = self.issues(flow)
        self.assertTrue(any("next-move" in text and "max" in text for text in messages), messages)

    def test_a_default_that_routes_to_build_is_refused_even_with_max(self):
        flow = spec_example()
        step_of(flow, "next-move")["inputs"]["default"] = "rebuild"
        messages = self.issues(flow)
        self.assertTrue(any("next-move" in text and "default" in text for text in messages), messages)

    def test_an_ask_human_is_held_to_the_same_rules(self):
        flow = spec_example()
        ask = {"id": "confirm", "type": "ask_human", "version": 2, "at": "before_build",
               "inputs": {"question": "Again?", "options": [{"id": "again", "label": "Again", "then": ["build"]},
                                                              {"id": "no", "label": "No"}], "default": "no"},
               "reason": "test"}
        flow["steps"].append(ask)
        step_of(flow, "tickets")["inputs"]["steps"].append("confirm")
        messages = self.issues(flow)
        self.assertTrue(any("confirm" in text and "max" in text for text in messages), messages)
        ask["inputs"]["max"] = 2
        self.assertEqual(self.issues(flow), [])

    def test_looser_than_the_mode_needs_unsafe(self):
        flow = version2("careful")
        step_of(flow, "ticket-review")["inputs"]["reviewers"] = 1
        messages = self.issues(flow)
        self.assertTrue(any("unsafe" in text for text in messages), messages)
        flow["unsafe"] = "One reviewer is enough here."
        self.assertEqual(self.issues(flow), [])

    def test_unsafe_never_excuses_a_missing_floor_item(self):
        flow = version2("careful")
        remove(flow, "floor-guard")
        step_of(flow, "footprint")["needs"] = ["ticket-gate"]
        flow["unsafe"] = "Trust the builder."
        messages = self.issues(flow)
        self.assertTrue(any("floor-guard" in text for text in messages), messages)
        self.assertFalse(any("unsafe" in text for text in messages), messages)

    def test_a_looser_appended_step_alone_needs_no_unsafe(self):
        flow = spec_example()
        self.assertNotIn("unsafe", flow)
        self.assertEqual(self.issues(flow), [])


@unittest.skipUnless(find_spec("jsonschema"), "requires the optional blocks extra")
class FloorInValidator(unittest.TestCase):
    def test_templates_validate_with_the_floor_check(self):
        for mode in MODES:
            with self.subTest(mode=mode):
                result = catalog.validate_flow(version2(mode))
                self.assertEqual(result, {"valid": True, "checks": ["schema", "local_graph", "floor"], "issues": []})

    def test_the_spec_example_validates(self):
        self.assertEqual(catalog.validate_flow(spec_example())["valid"], True)

    def test_version_1_flows_are_not_floor_checked(self):
        flow = mode_flow("careful")
        remove(flow, "floor-guard")
        step_of(flow, "footprint")["needs"] = ["ticket-gate"]
        result = catalog.validate_flow(flow)
        self.assertEqual(result, {"valid": True, "checks": ["schema", "local_graph"], "issues": []})

    def test_a_flow_without_the_floor_guard_is_invalid(self):
        flow = version2("careful")
        remove(flow, "floor-guard")
        step_of(flow, "footprint")["needs"] = ["ticket-gate"]
        result = catalog.validate_flow(flow)
        self.assertFalse(result["valid"])
        self.assertEqual(result["checks"], ["schema", "local_graph", "floor"])
        messages = floor_messages(result)
        self.assertTrue(any("floor-guard" in text for text in messages), messages)

    def test_floor_is_skipped_when_the_graph_fails(self):
        flow = version2("careful")
        step_of(flow, "footprint")["needs"] = ["floor-guard-gone"]
        result = catalog.validate_flow(flow)
        self.assertFalse(result["valid"])
        self.assertEqual(result["checks"], ["schema", "local_graph"])

    def test_a_decide_without_default_is_a_schema_issue(self):
        flow = spec_example()
        del step_of(flow, "next-move")["inputs"]["default"]
        result = catalog.validate_flow(flow)
        self.assertFalse(result["valid"])

    def test_decide_by_a_writer_option_without_max_and_default_to_build_are_refused(self):
        flow = spec_example()
        step_of(flow, "next-move")["inputs"]["by"] = "ticket-builder"
        self.assertTrue(floor_messages(catalog.validate_flow(flow)))
        flow = spec_example()
        del step_of(flow, "next-move")["inputs"]["max"]
        self.assertTrue(floor_messages(catalog.validate_flow(flow)))
        flow = spec_example()
        step_of(flow, "next-move")["inputs"]["default"] = "consult"
        self.assertTrue(floor_messages(catalog.validate_flow(flow)))

    def test_looser_than_the_mode_validates_once_unsafe_is_added(self):
        flow = version2("careful")
        step_of(flow, "ticket-review")["inputs"]["reviewers"] = 1
        result = catalog.validate_flow(flow)
        self.assertFalse(result["valid"])
        self.assertTrue(any("unsafe" in text for text in floor_messages(result)))
        flow["unsafe"] = "One reviewer is enough here."
        self.assertEqual(catalog.validate_flow(flow),
                         {"valid": True, "checks": ["schema", "local_graph", "floor"], "issues": []})


if __name__ == "__main__":
    unittest.main()
