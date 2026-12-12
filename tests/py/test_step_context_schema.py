"""The optional context input of a version 3 step: the schema, the limit and where it is refused."""

import sys
import unittest
from importlib.util import find_spec

import helpers

sys.path.insert(0, str(helpers.ROOT))
from feature_flow.plan import block_catalog as catalog
from feature_flow.plan.block_modes import mode_flow
from feature_flow.plan.block_modes_v3 import mode_flow_v3

BLOCKS = ("agent", "review", "scout", "tester", "consult")


def with_context(step_id, context, mode="careful"):
    flow = mode_flow_v3(mode)
    found = [s for s in flow["steps"] if s["id"] == step_id]
    found[0]["inputs"]["context"] = context
    return flow


def issues(flow):
    """Every issue except the floor's: a changed template step is the ratchet's concern (ticket 02)."""
    return [i for i in catalog.validate_flow(flow)["issues"] if i["code"] != "floor"]


@unittest.skipUnless(find_spec("jsonschema"), "requires the optional blocks extra")
class ContextIsAccepted(unittest.TestCase):
    def test_a_context_is_valid_on_each_step_that_dispatches_an_agent(self):
        for name in ("build", "ticket-review", "feature-review", "ticket-ask",
                     "build-scouts", "review-scouts", "tester"):
            with self.subTest(step=name):
                self.assertEqual(issues(with_context(name, "Prefer the small change.")), [])

    def test_an_appended_step_with_a_context_passes_the_whole_validation(self):
        flow = mode_flow_v3("careful")
        extra = dict(next(s for s in flow["steps"] if s["id"] == "build"), id="build-again", needs=[])
        extra["inputs"] = dict(extra["inputs"], context="Prefer the small change.")
        flow["steps"].append(extra)
        self.assertEqual(catalog.validate_flow(flow)["issues"], [])

    def test_the_limit_is_2000_characters(self):
        self.assertEqual(issues(with_context("build", "x" * 2000)), [])
        found = issues(with_context("build", "x" * 2001))
        self.assertTrue(found)
        self.assertTrue(all(i["path"].startswith("$.steps[") for i in found))

    def test_newline_and_tab_are_allowed(self):
        self.assertEqual(issues(with_context("build", "one\n\ttwo")), [])


@unittest.skipUnless(find_spec("jsonschema"), "requires the optional blocks extra")
class ContextIsRefused(unittest.TestCase):
    def test_a_bad_value_is_refused(self):
        for value in (5, None, ["a"], "", "   ", "a\x00b", "a\x07b"):
            with self.subTest(value=value):
                self.assertTrue(issues(with_context("build", value)))

    def test_a_step_that_dispatches_no_agent_is_refused(self):
        for name in ("smoke", "floor-guard", "ticket-gate", "acceptance-run"):
            with self.subTest(step=name):
                self.assertTrue(issues(with_context(name, "A note.")))

    def test_an_agent_of_another_role_is_refused(self):
        found = issues(with_context("plan", "A note."))
        self.assertTrue(any(i["code"] == "graph" and "plan" in i["message"] for i in found))

    def test_a_plan_phase_scout_is_refused(self):
        found = issues(with_context("plan-scouts", "A note."))
        self.assertTrue(any(i["code"] == "graph" and "plan-scouts" in i["message"] for i in found))
        self.assertTrue(all(i["path"].startswith("$.steps[") for i in found))

    def test_versions_one_and_two_refuse_it(self):
        for version in (1, 2):
            flow = mode_flow("careful")
            flow["version"] = version
            next(s for s in flow["steps"] if s["id"] == "build")["inputs"]["context"] = "A note."
            with self.subTest(version=version):
                self.assertTrue(issues(flow))


class ContextInTheCatalog(unittest.TestCase):
    def test_the_five_blocks_show_it_at_version_three(self):
        for name in BLOCKS:
            with self.subTest(block=name):
                self.assertIn("context", catalog.catalog_get(name, 3)["input_schema"]["properties"])

    def test_other_blocks_do_not(self):
        self.assertNotIn("context", catalog.catalog_get("gate", 3)["input_schema"]["properties"])

    def test_the_scaffold_is_unchanged(self):
        self.assertEqual(catalog.catalog_get("agent", 3)["scaffold"]["version"], 1)
        self.assertNotIn("context", catalog.catalog_get("agent", 3)["scaffold"]["inputs"])

    def test_versions_one_and_two_have_no_context(self):
        for version in (1, 2):
            for name in ("agent", "review"):
                with self.subTest(version=version, block=name):
                    self.assertNotIn("context", catalog.catalog_get(name, version)["input_schema"]["properties"])

    def test_with_context_never_changes_the_original(self):
        from feature_flow.plan import block_context
        original = {"properties": {"a": {}}}
        added = block_context.with_context(original)
        self.assertNotIn("context", original["properties"])
        self.assertIn("context", added["properties"])
        self.assertEqual(block_context.context_of({"inputs": {"context": "x"}}), "x")
        self.assertIsNone(block_context.context_of({"inputs": {}}))


if __name__ == "__main__":
    unittest.main()
