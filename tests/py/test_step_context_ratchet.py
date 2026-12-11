"""The ratchet classes every change of a step's context as looser (a free text can loosen a run)."""

import copy
import json
import sys
import unittest
from importlib.util import find_spec

from helpers import ROOT

sys.path.insert(0, str(ROOT))
from feature_flow.plan.block_modes_v3 import mode_flow_v3
from feature_flow.plan.block_ratchet import classify

MODES = ("small", "feature", "careful")
STEPS = ("build", "ticket-review", "feature-review", "ticket-ask", "build-scouts", "tester")
NOTE = "Use the retry helper."


def step_of(flow, ident):
    return next(item for item in flow["steps"] if item["id"] == ident)


def with_context(flow, ident, text):
    flow = copy.deepcopy(flow)
    inputs = step_of(flow, ident)["inputs"]
    if text is None:
        inputs.pop("context", None)
    else:
        inputs["context"] = text
    return flow


def appended(flow, step):
    flow = copy.deepcopy(flow)
    target = step_of(flow, "ticket-review")
    step = dict(step, needs=list(target.get("needs", [])))
    target["needs"] = [step["id"]]
    names = step_of(flow, "tickets")["inputs"]["steps"]
    names.insert(names.index("ticket-review"), step["id"])
    flow["steps"].append(step)
    return flow


def extra(kind, **inputs):
    return {"id": "extra", "type": kind, "version": 3, "inputs": inputs, "reason": "Added by the test."}


@unittest.skipUnless(find_spec("jsonschema"), "requires the optional blocks extra")
class ContextRatchet(unittest.TestCase):
    def test_a_context_added_changed_or_removed_is_looser(self):
        for mode in MODES:
            old = mode_flow_v3(mode)
            for ident in STEPS:
                if not any(item["id"] == ident for item in old["steps"]):
                    continue
                with self.subTest(mode=mode, step=ident):
                    added = with_context(old, ident, NOTE)
                    found = classify(old, added)
                    self.assertEqual(found["class"], "looser", found)
                    change, = found["changes"]
                    self.assertEqual((change["step"], change["change"]), (ident, "context"))
                    self.assertIn("added", change["why"])
                    self.assertEqual(classify(added, with_context(added, ident, "Another note."))["class"], "looser")
                    self.assertIn("changed", classify(added, with_context(added, ident, "Another note."))["changes"][0]["why"])
                    removed = classify(added, old)
                    self.assertEqual(removed["class"], "looser")
                    self.assertIn("removed", removed["changes"][0]["why"])

    def test_every_named_step_exists_in_some_mode(self):
        for ident in STEPS:
            self.assertTrue(any(item["id"] == ident for mode in MODES for item in mode_flow_v3(mode)["steps"]), ident)

    def test_the_same_context_on_both_is_none(self):
        old = with_context(mode_flow_v3("feature"), "build", NOTE)
        found = classify(old, copy.deepcopy(old))
        self.assertEqual((found["class"], found["changes"]), ("none", []))

    def test_an_appended_scout_is_stricter_without_a_context_and_looser_with_one(self):
        old = mode_flow_v3("careful")
        scout = extra("scout", role="explorer", phase="build", focus="Look at the callers.")
        self.assertEqual(classify(old, appended(old, scout))["class"], "stricter")
        scout["inputs"]["context"] = NOTE
        found = classify(old, appended(old, scout))
        self.assertEqual(found["class"], "looser", found)
        self.assertIn("context", [item["change"] for item in found["changes"]])

    def test_an_appended_read_only_consult_with_a_context_is_looser(self):
        old = mode_flow_v3("careful")
        consult = extra("consult", role="architect", question="Is the design sound?")
        self.assertEqual(classify(old, appended(old, consult))["class"], "stricter")
        consult["inputs"]["context"] = NOTE
        self.assertEqual(classify(old, appended(old, consult))["class"], "looser")

    def test_a_context_next_to_a_removed_floor_step_stays_forbidden(self):
        old = mode_flow_v3("careful")
        new = with_context(old, "build", NOTE)
        new["steps"] = [item for item in new["steps"] if item["id"] != "floor-guard"]
        for item in new["steps"]:
            item["needs"] = [n for n in item.get("needs", []) if n != "floor-guard"]
        found = classify(old, new)
        self.assertEqual(found["class"], "forbidden", found)
        self.assertIn("context", [item["change"] for item in found["changes"]])

    def test_version_two_is_unchanged(self):
        from feature_flow.plan.block_modes import mode_flow
        old = mode_flow("careful")
        new = copy.deepcopy(old)
        step_of(new, "build")["inputs"]["context"] = NOTE
        self.assertEqual(classify(old, new)["class"], "forbidden")


@unittest.skipUnless(find_spec("jsonschema"), "requires the optional blocks extra")
class ContextPropose(unittest.TestCase):
    def setUp(self):
        import test_block_propose as module
        self.module = module
        self.harness = module.BlockPropose("start")
        self.harness.setUp()
        self.addCleanup(self.harness.doCleanups)

    def flow(self):
        flow = mode_flow_v3("fix")
        flow["adopt"] = "stricter"
        return flow

    def test_a_context_added_to_build_is_looser_is_not_adopted_and_waits(self):
        h = self.harness
        h.start(self.flow())
        self.assertTrue(h.run_flow("next").startswith("BUILD "))
        new = h.flow_file()
        step_of(new, "build")["inputs"]["context"] = NOTE
        out = h.propose(new)
        cls, digest = h.digest(out)
        self.assertEqual(cls, "looser")
        self.assertNotIn("ADOPTED", out)
        self.assertRegex(out, r"(?m)^APPROVAL %s$" % digest)
        self.assertEqual(h.repo.head(), h.initial)
        self.assertEqual(json.loads(h.repo.path(self.module.FLOW).read_text(encoding="utf-8")), h.flow_file())
        self.assertIn("(looser) waits for the user's yes", h.run_flow("next", want=1))


if __name__ == "__main__":
    unittest.main()
