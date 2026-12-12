"""A step's context is shown: in the explain preview, in the plan lint warnings and in the three guides."""

import json
import sys
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path

import helpers

sys.path.insert(0, str(helpers.ROOT))
from feature_flow.commands.block_mcp_schemas import OUTPUT_SCHEMAS
from feature_flow.plan import block_catalog, lint
from feature_flow.plan.block_modes_v3 import mode_flow_v3

SHORT = "Use the retry helper."
LONG = "Use the retry helper in util/net.py.\nIt is imported by the http client. " * 6


def with_contexts(contexts, mode="careful"):
    flow = mode_flow_v3(mode)
    for step in flow["steps"]:
        if step["id"] in contexts:
            step["inputs"]["context"] = contexts[step["id"]]
    return flow


def lint_of(test, flow):
    tmp = tempfile.TemporaryDirectory()
    test.addCleanup(tmp.cleanup)
    plan = Path(tmp.name) / "plans" / "g"
    plan.mkdir(parents=True)
    (plan / "flow.json").write_text(json.dumps(flow), encoding="utf-8")
    return lint.flow_problems("plans/g", tmp.name)


@unittest.skipUnless(find_spec("jsonschema"), "requires the optional blocks extra")
class ContextIsShown(unittest.TestCase):
    def test_explain_shows_the_context_of_a_step_and_only_of_that_step(self):
        steps = {e["id"]: e for e in block_catalog.explain_flow(with_contexts({"build": SHORT}))["steps"]}
        self.assertEqual(steps["build"]["context"], SHORT)
        self.assertEqual([i for i, e in steps.items() if "context" in e], ["build"])

    def test_the_mcp_explain_result_validates_with_a_context(self):
        from jsonschema import Draft202012Validator

        result = block_catalog.explain_flow(with_contexts({"build": SHORT}))
        Draft202012Validator(OUTPUT_SCHEMAS["explain"]).validate(result)

    def test_lint_warns_once_per_step_with_a_context(self):
        errors, warnings = lint_of(self, with_contexts({"build": SHORT, "tester": "Keep tests short."}))
        self.assertEqual(errors, [])
        mine = [w for w in warnings if "carries a context" in w]
        self.assertEqual(len(mine), 2)
        self.assertIn('flow.json step build carries a context (21 characters): "Use the retry helper."', mine)
        self.assertIn('flow.json step tester carries a context (17 characters): "Keep tests short."', mine)

    def test_a_long_context_is_cut_at_200_characters_with_dots(self):
        _, warnings = lint_of(self, with_contexts({"build": LONG}))
        line = next(w for w in warnings if "carries a context" in w)
        self.assertIn("(%d characters)" % len(LONG), line)
        quote = line.split(': "', 1)[1]
        self.assertTrue(quote.endswith('..."'), quote)
        self.assertEqual(quote[:-4], LONG[:200].replace("\n", " "))

    def test_context_warnings_come_before_the_class_warning(self):
        _, warnings = lint_of(self, with_contexts({"build": SHORT}))
        first = [i for i, w in enumerate(warnings) if "carries a context" in w]
        cls = [i for i, w in enumerate(warnings) if "is class" in w]
        if cls:
            self.assertLess(max(first), min(cls))

    def test_a_flow_without_context_has_no_such_warning(self):
        _, warnings = lint_of(self, mode_flow_v3("careful"))
        self.assertEqual([w for w in warnings if "carries a context" in w], [])


class GuidesMentionIt(unittest.TestCase):
    def guide(self, name):
        return (helpers.ROOT / "guides" / name).read_text(encoding="utf-8")

    def test_the_plan_review_and_brief_guides_name_each_steps_context(self):
        self.assertIn("each step's context", self.guide("plan-review.md"))
        self.assertIn("each step's context", self.guide("brief.md"))

    def test_the_plan_guide_limits_a_context_to_what_the_brief_asks(self):
        self.assertIn("context", self.guide("plan.md"))


if __name__ == "__main__":
    unittest.main()
