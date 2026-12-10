"""The Block Flow version 2 schemas and the validation of version 2 flows."""

import sys
import unittest
from copy import deepcopy
from importlib.util import find_spec

import helpers

sys.path.insert(0, str(helpers.ROOT))
from feature_flow.plan import block_catalog as catalog
from feature_flow.plan.block_modes import mode_flow

V2_BLOCKS = ("when", "ask_human", "review", "decide")
EXAMPLE_STEPS = [
    {"id": "auth-touch", "type": "when", "version": 2, "at": "after_review",
     "inputs": {"condition": {"touches": "src/auth/"}, "then": ["security-review"]},
     "reason": "Sign-in code gets a security review even at level 2."},
    {"id": "security-review", "type": "review", "version": 2,
     "inputs": {"reviewers": 1, "rounds": 2, "on_fail": "build", "scope": "ticket", "specialty": "security"},
     "reason": "Probe the sign-in change as a hostile caller."},
    {"id": "twice-failed", "type": "when", "version": 2, "at": "on_fail",
     "inputs": {"condition": {"failures": {"at_least": 2}}, "then": ["next-move"]},
     "reason": "Two failed rounds usually mean the plan, not the code."},
    {"id": "next-move", "type": "decide", "version": 2,
     "inputs": {"by": "flow-architect", "question": "This ticket failed twice. What next?",
                "options": [{"id": "rebuild", "label": "Build again with the findings", "then": ["build"]},
                            {"id": "consult", "label": "Ask the product owner first", "then": ["ask-po", "build"]},
                            {"id": "halt", "label": "Stop for the user", "then": ["stop"]}],
                "default": "halt", "max": 1},
     "reason": "A fresh architect reads the findings and picks the cheapest way on."},
    {"id": "ask-po", "type": "agent", "version": 1, "inputs": {"role": "flow-po", "access": "read"},
     "reason": "Ask the product owner whether the ticket's behaviour is what the spec means."},
]


def example_flow(extra=(), root=("auth-touch", "twice-failed")):
    flow = mode_flow("careful")
    flow["version"] = 2
    steps = flow["steps"]
    next(s for s in steps if s["id"] == "tickets")["inputs"]["steps"].extend(root)
    steps.extend(deepcopy(EXAMPLE_STEPS))
    steps.extend(deepcopy(list(extra)))
    return flow


def step_of(flow, name):
    return next(s for s in flow["steps"] if s["id"] == name)


class Catalog(unittest.TestCase):
    def test_version_two_set_and_unknown_blocks(self):
        self.assertEqual(len(catalog.catalog_list()["blocks"]), 12)
        entries = catalog.catalog_list(2)["blocks"]
        self.assertEqual(len(entries), 13)
        self.assertEqual({e["type"]: e["version"] for e in entries if e["version"] == 2}, {n: 2 for n in V2_BLOCKS})
        self.assertEqual(sum(1 for e in entries if e["version"] == 1), 9)
        scaffold = catalog.catalog_get("decide", 2)["scaffold"]
        self.assertEqual((scaffold["type"], scaffold["version"]), ("decide", 2))
        self.assertEqual(catalog.catalog_get("agent", 2)["scaffold"]["version"], 1)
        self.assertEqual(catalog.catalog_get("when", 1)["scaffold"]["version"], 1)
        with self.assertRaisesRegex(ValueError, "Unknown Block Flow v1 block"):
            catalog.catalog_get("decide")


@unittest.skipUnless(find_spec("jsonschema"), "requires the optional blocks extra")
class Version2(unittest.TestCase):
    def issues(self, flow):
        result = catalog.validate_flow(flow)
        return [i["message"] for i in result["issues"]]

    def assertRefused(self, flow, text):
        result = catalog.validate_flow(flow)
        self.assertFalse(result["valid"])
        self.assertTrue(any(text in i["message"] for i in result["issues"]), result["issues"])

    def test_the_example_validates(self):
        self.assertEqual(catalog.validate_flow(example_flow()), {
            "valid": True, "checks": ["schema", "local_graph", "floor"], "issues": [],
        })

    def test_block_examples_validate_against_their_schemas(self):
        from jsonschema import Draft202012Validator

        for name in V2_BLOCKS:
            with self.subTest(block=name):
                data = catalog.catalog_get(name, 2)
                for key in ("input_schema", "result_schema"):
                    Draft202012Validator.check_schema(data[key])
                self.assertTrue(data["result_schema"]["required"])
                validator = Draft202012Validator(data["input_schema"])
                self.assertTrue(data["input_schema"]["examples"])
                for example in data["input_schema"]["examples"]:
                    validator.validate(example)
        self.assertEqual(catalog.catalog_get("decide", 2)["result_schema"]["required"], ["choice", "by", "reason"])

    def test_flow_header_and_step_versions(self):
        flow = example_flow()
        flow["adopt"] = "stricter"
        flow["unsafe"] = "legacy flow"
        self.assertTrue(catalog.validate_flow(flow)["valid"])
        for key, value in (("adopt", "looser"), ("unsafe", ""), ("flow", "export"), ("version", 3)):
            bad = example_flow()
            bad[key] = value
            self.assertFalse(catalog.validate_flow(bad)["valid"], key)
        bad = example_flow()
        step_of(bad, "ask-po")["version"] = 2
        self.assertFalse(catalog.validate_flow(bad)["valid"])
        bad = example_flow()
        step_of(bad, "next-move")["version"] = 1
        self.assertFalse(catalog.validate_flow(bad)["valid"])
        bad = example_flow()
        step_of(bad, "auth-touch")["at"] = "sometime"
        self.assertFalse(catalog.validate_flow(bad)["valid"])

    def test_inputs_validate_against_the_schema_of_the_step_version(self):
        flow = example_flow()
        step_of(flow, "security-review")["version"] = 1
        self.assertFalse(catalog.validate_flow(flow)["valid"])
        flow = example_flow()
        step_of(flow, "next-move")["inputs"]["default"] = 3
        self.assertFalse(catalog.validate_flow(flow)["valid"])

    def test_unknown_route_target_is_refused_but_route_words_are_not(self):
        flow = example_flow()
        step_of(flow, "auth-touch")["inputs"]["then"] = ["nowhere"]
        self.assertRefused(flow, "Unknown or multiply owned child: nowhere")

    def test_options_own_steps_and_may_share_a_target(self):
        flow = example_flow()
        options = step_of(flow, "next-move")["inputs"]["options"]
        options[0]["then"] = ["ask-po", "build"]
        self.assertTrue(catalog.validate_flow(flow)["valid"])
        step_of(flow, "auth-touch")["inputs"]["then"] = ["security-review", "ask-po"]
        self.assertRefused(flow, "multiply owned child: ask-po")

    def test_no_step_may_be_called_stop(self):
        flow = example_flow(extra=[{"id": "stop", "type": "agent", "version": 1,
                                    "inputs": {"role": "flow-po", "access": "read"}, "reason": "A stop step."}])
        self.assertRefused(flow, "stop")

    def test_at_only_on_a_step_nothing_owns(self):
        flow = example_flow()
        step_of(flow, "security-review")["at"] = "after_review"
        self.assertRefused(flow, "at")

    def test_appended_review_routes_to_build_or_stop(self):
        flow = example_flow()
        step_of(flow, "security-review")["inputs"]["on_fail"] = "stop"
        self.assertTrue(catalog.validate_flow(flow)["valid"])
        step_of(flow, "security-review")["inputs"]["on_fail"] = "ticket-gate"
        self.assertRefused(flow, "on_fail")

    def test_decision_condition_may_name_a_decide_step(self):
        pick = {"id": "pick", "type": "decide", "version": 2, "at": "before_build",
                "inputs": {"by": "flow-architect", "question": "Which way?",
                           "options": [{"id": "go", "label": "Go", "then": []},
                                       {"id": "halt", "label": "Halt", "then": ["stop"]}],
                           "default": "go"},
                "reason": "Pick the way."}
        after = {"id": "after-pick", "type": "when", "version": 2, "at": "before_build", "needs": ["pick"],
                 "inputs": {"condition": {"decision": "pick", "choice": "go"}, "then": ["stop"]},
                 "reason": "Act on the pick."}
        flow = example_flow(extra=[pick, after], root=("auth-touch", "twice-failed", "pick", "after-pick"))
        self.assertTrue(catalog.validate_flow(flow)["valid"], catalog.validate_flow(flow))
        step_of(flow, "after-pick")["inputs"]["condition"]["choice"] = "missing"
        self.assertRefused(flow, "Unknown decision choice: missing")

    def test_after_tickets_when_refuses_ticket_facts(self):
        def late(condition):
            step = {"id": "late", "type": "when", "version": 2, "at": "after_tickets",
                    "inputs": {"condition": condition, "then": ["stop"]}, "reason": "Late check."}
            flow = example_flow(extra=[step])
            flow["steps"][3]["inputs"]["then"].append("late")
            return flow

        self.assertTrue(catalog.validate_flow(late({"mode": "careful"}))["valid"])
        for condition in ({"level": 3}, {"touches": "src/"}, {"failures": {"at_least": 1}},
                          {"not": {"attempt": {"at_least": 2}}},
                          {"all": [{"mode": "careful"}, {"check": "footprint", "result": "failed"}]}):
            with self.subTest(condition=condition):
                self.assertRefused(late(condition), "ticket fact")

    def test_default_must_name_an_option(self):
        flow = example_flow()
        step_of(flow, "next-move")["inputs"]["default"] = "elsewhere"
        self.assertRefused(flow, "default")

    def test_version_one_results_are_unchanged(self):
        from feature_flow.commands.block_mcp_schemas import OUTPUT_SCHEMAS
        from jsonschema import Draft202012Validator

        for flow in (catalog.sample_flow(), mode_flow("careful")):
            self.assertEqual(catalog.validate_flow(flow),
                             {"valid": True, "checks": ["schema", "local_graph"], "issues": []})
            preview = catalog.explain_flow(flow)
            self.assertEqual(
                [sorted(s) for s in preview["steps"]], [["id", "needs", "owner", "reason", "type"]] * len(flow["steps"]))
            Draft202012Validator(OUTPUT_SCHEMAS["explain"]).validate(preview)
        bad = mode_flow("careful")
        bad["steps"].append(deepcopy(EXAMPLE_STEPS[3]))
        result = catalog.validate_flow(bad)
        self.assertFalse(result["valid"])
        self.assertEqual(result["checks"], ["schema"])

    def test_explain_passes_its_output_schema(self):
        from feature_flow.commands.block_mcp_schemas import OUTPUT_SCHEMAS
        from jsonschema import Draft202012Validator

        preview = catalog.explain_flow(example_flow())
        Draft202012Validator(OUTPUT_SCHEMAS["explain"]).validate(preview)
        by_id = {s["id"]: s for s in preview["steps"]}
        self.assertEqual(by_id["next-move"]["version"], 2)
        self.assertEqual(by_id["ask-po"]["owner"], "next-move")
        self.assertEqual(by_id["auth-touch"]["owner"], "tickets")


if __name__ == "__main__":
    unittest.main()
