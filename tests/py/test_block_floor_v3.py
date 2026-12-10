"""The floor and the ratchet of version 3 flows: reorders keep the floor, and each change has its class."""

import copy
import sys
import unittest
from importlib.util import find_spec

from helpers import ROOT

sys.path.insert(0, str(ROOT))
from feature_flow.plan import block_catalog as catalog
from feature_flow.plan import block_floor
from feature_flow.plan.block_modes_v3 import mode_flow_v3
from feature_flow.plan.block_ratchet import classify

MODES = ("fix", "small", "feature", "careful", "explore")


def step_of(flow, ident):
    return next(item for item in flow["steps"] if item["id"] == ident)


def ticket_names(flow):
    return step_of(flow, "tickets")["inputs"]["steps"]


def remove(flow, ident):
    """Drop a ticket step, and every link to it."""
    flow = copy.deepcopy(flow)
    gone = step_of(flow, ident)
    flow["steps"] = [item for item in flow["steps"] if item["id"] != ident]
    ticket_names(flow).remove(ident)
    for item in flow["steps"]:
        if ident in item.get("needs", []):
            item["needs"] = [n for n in item["needs"] if n != ident] + [
                n for n in gone.get("needs", []) if n not in item["needs"]]
    return flow


def move(flow, ident, after=None, before=None):
    """Place ticket step `ident` after (or before) another ticket step, its needs rewired."""
    flow = copy.deepcopy(flow)
    mover = step_of(flow, ident)
    for item in flow["steps"]:
        if item is not mover and ident in item.get("needs", []):
            item["needs"] = [n for n in item["needs"] if n != ident] + [
                n for n in mover.get("needs", []) if n not in item["needs"]]
    names = ticket_names(flow)
    names.remove(ident)
    if after:
        for item in flow["steps"]:
            if item is not mover and after in item.get("needs", []) and item["id"] in names:
                item["needs"] = [ident if n == after else n for n in item["needs"]]
        mover["needs"] = [after]
        names.insert(names.index(after) + 1, ident)
    else:
        target = step_of(flow, before)
        mover["needs"] = list(target.get("needs", []))
        target["needs"] = [ident]
        names.insert(names.index(before), ident)
    return flow


def append(flow, new, before="ticket-review", scope="ticket"):
    flow = copy.deepcopy(flow)
    target = step_of(flow, before)
    new = dict(new, needs=list(target.get("needs", [])))
    target["needs"] = [new["id"]]
    if scope == "ticket":
        names = ticket_names(flow)
        names.insert(names.index(before), new["id"])
    flow["steps"].append(new)
    return flow


def extra(kind, ident="extra", **inputs):
    return {"id": ident, "type": kind, "version": 3 if kind in ("scout", "tester", "consult", "handoff") else 1,
            "inputs": inputs, "reason": "Added by the test."}


def one(flow, name):
    return classify(mode_flow_v3("careful"), flow)["class"] == name


@unittest.skipUnless(find_spec("jsonschema"), "requires the optional blocks extra")
class FloorRulesVersionThree(unittest.TestCase):
    def messages(self, flow):
        found = block_floor.check(flow)
        for item in found:
            self.assertEqual(item["code"], "floor")
            self.assertTrue(item["message"].startswith("floor: "), item)
        return [item["message"] for item in found]

    def test_the_five_templates_keep_the_floor(self):
        for mode in MODES:
            with self.subTest(mode=mode):
                flow = mode_flow_v3(mode)
                self.assertEqual(self.messages(flow), [])
                self.assertEqual(catalog.validate_flow(flow)["issues"], [])
                self.assertIn("floor", catalog.validate_flow(flow)["checks"])

    def test_a_floor_guard_after_the_review_is_refused_and_named(self):
        flow = move(mode_flow_v3("careful"), "floor-guard", after="ticket-review")
        result = catalog.validate_flow(flow)
        self.assertFalse(result["valid"])
        floor = [item for item in result["issues"] if item["code"] == "floor"]
        self.assertTrue(floor and any("floor-guard" in item["message"] for item in floor), result)

    def test_each_floor_check_must_precede_the_review(self):
        for name in ("floor-guard", "footprint", "test-first"):
            with self.subTest(name=name):
                flow = move(mode_flow_v3("careful"), name, after="ticket-review")
                self.assertTrue(any(name in text for text in self.messages(flow)), name)

    def test_a_check_moved_later_but_before_the_review_keeps_the_floor(self):
        flow = move(mode_flow_v3("careful"), "done-when", before="floor-guard")
        self.assertEqual(self.messages(flow), [])

    def test_a_removed_floor_check_is_named(self):
        for name in ("floor-guard", "footprint", "test-first"):
            with self.subTest(name=name):
                self.assertTrue(any(name in text for text in self.messages(remove(mode_flow_v3("careful"), name))))

    def test_a_removed_smoke_is_refused(self):
        self.assertTrue(any("smoke" in text for text in self.messages(remove(mode_flow_v3("careful"), "smoke"))))

    def test_the_base_gate_must_precede_the_tickets(self):
        flow = mode_flow_v3("careful")
        step_of(flow, "base-gate")["needs"] = ["tickets"]
        step_of(flow, "tester")["needs"] = []
        step_of(flow, "tickets")["needs"] = ["tester"]
        self.assertTrue(any("base-gate" in text for text in self.messages(flow)), self.messages(flow))

    def test_smoke_must_precede_the_build(self):
        flow = move(mode_flow_v3("careful"), "smoke", after="build")
        self.assertTrue(any("smoke" in text for text in self.messages(flow)), self.messages(flow))

    def test_a_stricter_appended_check_keeps_the_floor(self):
        flow = append(mode_flow_v3("careful"), extra("run_check", check_id="compat"))
        self.assertEqual(self.messages(flow), [])

    def test_a_looser_flow_without_unsafe_is_not_a_floor_issue(self):
        flow = move(mode_flow_v3("careful"), "ticket-gate", after="done-when")
        self.assertEqual(self.messages(flow), [])


class RatchetVersionThree(unittest.TestCase):
    def test_an_unchanged_template_has_no_class(self):
        for mode in MODES:
            with self.subTest(mode=mode):
                self.assertEqual(classify(mode_flow_v3(mode), mode_flow_v3(mode)), {"class": "none", "changes": []})

    def test_moving_a_check_earlier_is_stricter(self):
        self.assertTrue(one(move(mode_flow_v3("careful"), "done-when", before="footprint"), "stricter"))

    def test_moving_a_gate_later_is_looser(self):
        self.assertTrue(one(move(mode_flow_v3("careful"), "ticket-gate", after="done-when"), "looser"))

    def test_moving_a_template_agent_step_later_is_looser(self):
        self.assertTrue(one(move(mode_flow_v3("careful"), "build-scouts", after="build"), "looser"))

    def test_removing_a_non_floor_template_step_is_looser(self):
        self.assertTrue(one(remove(mode_flow_v3("careful"), "ticket-ask"), "looser"))

    def test_removing_a_floor_step_is_forbidden(self):
        for name in ("floor-guard", "footprint", "test-first", "smoke"):
            with self.subTest(name=name):
                self.assertTrue(one(remove(mode_flow_v3("careful"), name), "forbidden"))

    def test_reordering_floor_steps_among_themselves_is_forbidden(self):
        self.assertTrue(one(move(mode_flow_v3("careful"), "floor-guard", after="footprint"), "forbidden"))

    def test_the_tester_after_a_ticket_is_scope(self):
        flow = mode_flow_v3("careful")
        step_of(flow, "tester")["inputs"]["after_ticket"] = "01"
        self.assertTrue(one(flow, "scope"))

    def test_the_tester_moved_in_the_graph_is_scope(self):
        flow = mode_flow_v3("careful")
        step_of(flow, "tickets")["needs"] = ["base-gate"]
        step_of(flow, "tester")["needs"] = ["tickets"]
        step_of(flow, "acceptance-run")["needs"] = ["tester"]
        self.assertTrue(one(flow, "scope"))

    def test_a_changed_template_step_is_forbidden(self):
        flow = mode_flow_v3("careful")
        step_of(flow, "ticket-review")["inputs"]["reviewers"] = 1
        self.assertTrue(one(flow, "forbidden"))

    def test_appended_stricter_kinds(self):
        cases = (
            extra("run_check", check_id="compat"),
            extra("scout", phase="review", enabled=True),
            extra("consult", role="architect", question="Is this sound?"),
            extra("agent", role="flow-po", access="read"),
            extra("when", condition={"mode": "careful"}, then=[]),
        )
        for new in cases:
            with self.subTest(kind=new["type"]):
                flow = append(mode_flow_v3("careful"), new)
                self.assertEqual(classify(mode_flow_v3("careful"), flow, checks={"compat"})["class"], "stricter")

    def test_appended_run_level_kinds(self):
        for kind, inputs, name in (
            ("acceptance_run", {"on_fail": "fixes"}, "stricter"),
            ("fix_tickets", {"source": "acceptance", "max_rounds": 1}, "stricter"),
            ("handoff", {"after_tickets": 2}, "stricter"),
            ("tester", {}, "scope"),
            ("brainstorm", {"type": "by-user"}, "looser"),
            ("plan_repair", {"on": "stuck"}, "looser"),
        ):
            with self.subTest(kind=kind):
                flow = append(mode_flow_v3("careful"), extra(kind, **inputs), scope="feature")
                self.assertEqual(classify(mode_flow_v3("careful"), flow)["class"], name)

    def test_an_unregistered_check_is_forbidden(self):
        flow = append(mode_flow_v3("careful"), extra("run_check", check_id="nope"))
        self.assertEqual(classify(mode_flow_v3("careful"), flow, checks={"compat"})["class"], "forbidden")

    def test_anything_that_may_write_is_forbidden(self):
        for new in (extra("agent", role="ticket-builder", access="workspace"),
                    extra("agent", role="ticket-builder", access="read"),
                    extra("decide", by="ticket-builder", question="?", options=[], default="x"),
                    extra("command", name="Smoke")):
            with self.subTest(new=new["type"]):
                flow = append(mode_flow_v3("careful"), new)
                self.assertEqual(classify(mode_flow_v3("careful"), flow)["class"], "forbidden")

    def test_versions_one_and_two_are_classified_as_before(self):
        from feature_flow.plan.block_modes import mode_flow

        old = mode_flow("careful")
        self.assertEqual(classify(old, old), {"class": "none", "changes": []})
        new = copy.deepcopy(old)
        new["steps"].pop()
        self.assertEqual(classify(old, new)["class"], "forbidden")


if __name__ == "__main__":
    unittest.main()
