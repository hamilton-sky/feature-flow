"""The five built-in modes written out fully as Block Flow version 3 documents."""

import json
import sys
import unittest
from importlib.util import find_spec

from helpers import ROOT

sys.path.insert(0, str(ROOT))
from feature_flow.plan.block_catalog import validate_flow
from feature_flow.plan.block_modes import mode_flow
from feature_flow.plan.block_modes_v3 import mode_flow_v3
from feature_flow.plan.modes import ORDER

needs_jsonschema = unittest.skipUnless(find_spec("jsonschema"), "requires the optional blocks extra")
BUILD = tuple(mode for mode in ORDER if mode != "explore")
NEW_RUN = ("tester", "acceptance-run", "acceptance-fixes", "plan-repair", "handoff")
NEW_TICKET = ("build-scouts", "ticket-ask", "review-scouts")
# Named exception to "a kept step keeps its inputs": step id -> input -> (version 1 value, version 3 value).
# validate_flow checks a version 3 flow with no template ids, so every review counts as an appended one and
# may only fail to "build" or "stop". The failure path of the feature review is the explicit
# "feature-review-fixes" step (asserted below), not a jump back to the tickets loop.
CHANGED_INPUTS = {"feature-review": {"on_fail": ("tickets", "build")}}


def index(flow):
    return {step["id"]: step for step in flow["steps"]}


def ancestors(flow, name, found=None):
    found = set() if found is None else found
    for need in index(flow)[name].get("needs", []):
        if need not in found:
            found.add(need)
            ancestors(flow, need, found)
    return found


@needs_jsonschema
class ModeDocuments(unittest.TestCase):
    def test_every_mode_is_a_valid_version_three_flow(self):
        for mode in ORDER:
            with self.subTest(mode=mode):
                flow = mode_flow_v3(mode)
                self.assertEqual((flow["flow"], flow["version"]), (mode, 3))
                self.assertEqual(validate_flow(flow), {
                    "valid": True, "checks": ["schema", "local_graph", "rules", "floor"], "issues": []})

    def test_step_ids_are_unique(self):
        for mode in ORDER:
            ids = [step["id"] for step in mode_flow_v3(mode)["steps"]]
            self.assertEqual(len(ids), len(set(ids)), mode)

    def test_every_version_one_step_is_kept_with_its_id_type_and_inputs(self):
        for mode in ORDER:
            with self.subTest(mode=mode):
                new, old = index(mode_flow_v3(mode)), mode_flow(mode)["steps"]
                for step in old:
                    kept = new[step["id"]]
                    self.assertEqual(kept["reason"], step["reason"])
                    self.assertTrue(set(step.get("needs", [])) <= ancestors(mode_flow_v3(mode), step["id"]) or
                                    step["id"] in ("explore",), step["id"])
                    if step["id"] == "explore":
                        self.assertEqual((kept["type"], kept["version"]), ("brainstorm", 3))
                        continue
                    self.assertEqual((kept["type"], kept["version"]), (step["type"], 1))
                    inputs, expected = kept["inputs"], dict(step["inputs"])
                    if step["id"] == "tickets":
                        self.assertEqual(
                            [name for name in inputs["steps"] if name not in NEW_TICKET], expected.pop("steps"))
                        inputs = {key: value for key, value in inputs.items() if key != "steps"}
                    if step["id"] == "build-approved":
                        self.assertEqual([name for name in inputs["then"] if name not in NEW_RUN
                                          and name != "feature-review-fixes"], expected.pop("then"))
                        inputs = {key: value for key, value in inputs.items() if key != "then"}
                    inputs = dict(inputs)
                    for key, (before, after) in CHANGED_INPUTS.get(step["id"], {}).items():
                        self.assertEqual(expected.pop(key), before)
                        self.assertEqual(inputs.pop(key), after)
                        if step["id"] == "feature-review":
                            fixes = new["feature-review-fixes"]
                            self.assertEqual(fixes["inputs"]["source"], "feature-review")
                            self.assertIn("feature-review", fixes["needs"])
                    self.assertEqual(inputs, expected, step["id"])

    def test_new_steps_are_version_three_blocks(self):
        for mode in BUILD:
            flow = index(mode_flow_v3(mode))
            for name in (*NEW_RUN, *NEW_TICKET):
                self.assertEqual(flow[name]["version"], 3, (mode, name))
            self.assertIn("reason", flow["handoff"])
            self.assertEqual(flow["handoff"]["inputs"], {"after_tickets": "by-mode"})
            self.assertEqual(flow["acceptance-run"]["inputs"], {"on_fail": "acceptance-fixes"})
            self.assertEqual(flow["acceptance-fixes"]["inputs"]["source"], "acceptance")
            self.assertEqual(flow["ticket-ask"]["inputs"]["from"], "agent")
            self.assertEqual(flow["ticket-ask"]["type"], "consult")
            self.assertEqual(flow["build-scouts"]["inputs"]["phase"], "build")
            self.assertEqual(flow["review-scouts"]["inputs"]["phase"], "review")
            self.assertEqual(flow["build-scouts"]["inputs"]["enabled"], "by-mode")
            self.assertEqual(flow["tester"]["inputs"], {})

    def test_the_new_ticket_steps_stand_in_the_ticket_loop_in_order(self):
        for mode in BUILD:
            flow = mode_flow_v3(mode)
            names = index(flow)["tickets"]["inputs"]["steps"]
            self.assertTrue(set(NEW_TICKET) <= set(names), mode)
            self.assertLess(names.index("build-scouts"), names.index("build"))
            self.assertLess(names.index("ticket-ask"), names.index("review-scouts"))
            self.assertIn("build-scouts", ancestors(flow, "build"))
            self.assertIn("test-first", ancestors(flow, "ticket-ask"))
            self.assertIn("ticket-ask", ancestors(flow, "review-scouts"))
            first_review = "ticket-review" if mode in ("fix", "careful") else "boundary"
            self.assertIn("review-scouts", ancestors(flow, first_review))

    def test_the_tester_comes_before_the_tickets(self):
        for mode in BUILD:
            flow = mode_flow_v3(mode)
            steps = index(flow)
            self.assertIn("tester", steps["tickets"]["needs"])
            self.assertEqual(steps["tester"].get("needs", []), ["base-gate"] if "base-gate" in steps else [])

    def test_acceptance_fixes_and_the_handoff_come_after_the_tickets(self):
        for mode in BUILD:
            flow = mode_flow_v3(mode)
            self.assertIn("tickets", ancestors(flow, "acceptance-run"))
            self.assertIn("acceptance-run", ancestors(flow, "acceptance-fixes"))
            self.assertIn("acceptance-fixes", ancestors(flow, "handoff"))

    def test_the_feature_review_is_followed_by_its_fix_tickets(self):
        for mode in BUILD:
            flow = index(mode_flow_v3(mode))
            if mode in ("small", "feature", "careful"):
                self.assertEqual(flow["feature-review-fixes"]["inputs"]["source"], "feature-review")
                self.assertIn("feature-review", flow["feature-review-fixes"]["needs"])
            else:
                self.assertNotIn("feature-review-fixes", flow)

    def test_the_brainstorm_rule_per_mode(self):
        for mode in ORDER:
            flow = mode_flow_v3(mode)
            steps = index(flow)
            if mode in ("small", "fix"):
                self.assertNotIn("brainstorm", steps)
                self.assertFalse([s for s in flow["steps"] if s["type"] == "brainstorm"], mode)
                continue
            if mode == "explore":
                self.assertEqual(steps["explore"]["type"], "brainstorm")
                self.assertEqual(steps["explore"]["inputs"]["type"], "explore")
                self.assertEqual(steps["go-no-go"]["needs"], ["explore"])
                continue
            self.assertEqual(steps["brainstorm"]["type"], "brainstorm")
            self.assertIn("brainstorm", ancestors(flow, "plan"))
            self.assertIs(steps["brainstorm"]["inputs"].get("offer", False), mode == "feature")

    def test_the_plan_scouts_come_before_the_plan_except_in_fix_and_explore(self):
        for mode in ORDER:
            flow = mode_flow_v3(mode)
            steps = index(flow)
            if mode in ("fix", "explore"):
                self.assertNotIn("plan-scouts", steps)
                continue
            self.assertEqual((steps["plan-scouts"]["type"], steps["plan-scouts"]["inputs"]["phase"],
                              steps["plan-scouts"]["inputs"]["enabled"]), ("scout", "plan", "by-mode"))
            self.assertIn("plan-scouts", ancestors(flow, "plan"))

    def test_build_approved_starts_every_run_level_step(self):
        for mode in BUILD:
            flow = index(mode_flow_v3(mode))
            then = set(flow["build-approved"]["inputs"]["then"])
            for name in ("tickets", "tester", "acceptance-run", "acceptance-fixes", "plan-repair", "handoff"):
                self.assertIn(name, then, (mode, name))


class PlainModes(unittest.TestCase):
    def test_an_unknown_mode_is_rejected_with_the_version_one_message(self):
        with self.assertRaises(ValueError) as caught:
            mode_flow_v3("unknown")
        with self.assertRaises(ValueError) as old:
            mode_flow("unknown")
        self.assertEqual(str(caught.exception), str(old.exception))

    def test_a_plain_mode_flow_is_unchanged_by_building_the_version_three_one(self):
        for mode in ORDER:
            before = json.dumps(mode_flow(mode), sort_keys=True)
            mode_flow_v3(mode)
            self.assertEqual(json.dumps(mode_flow(mode), sort_keys=True), before)
            self.assertEqual(mode_flow(mode)["version"], 1)

    def test_each_call_returns_a_fresh_document(self):
        first = mode_flow_v3("careful")
        first["steps"].clear()
        self.assertTrue(mode_flow_v3("careful")["steps"])


if __name__ == "__main__":
    unittest.main()
