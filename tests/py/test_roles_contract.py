import unittest

import helpers

ROOT = helpers.ROOT

ROLE_FILES = ("ticket-builder", "ticket-reviewer", "flow-tester", "flow-scout", "flow-web", "flow-architect",
              "flow-designer", "flow-po", "flow-advisor", "feature-planner", "plan-reviewer", "flow-lens",
              "flow-skeptic")
COMPILED = {"ticket-builder", "flow-tester", "ticket-reviewer", "feature-planner", "plan-reviewer"}
GUIDES = ("build", "review", "review-quality", "review-single", "review-feature", "test", "plan", "plan-review",
          "replan")


def _read(path):
    return (ROOT / path).read_text(encoding="utf-8")


class RolesContractTests(unittest.TestCase):
    def test_compiled_roles_leave_the_ending_to_the_contract(self):
        for name in ROLE_FILES:
            text = _read("agents/%s.md" % name)
            if name in COMPILED:
                self.assertNotIn("STATUS:", text, name)
                self.assertIn("reply format", text, name)
            else:
                self.assertIn("STATUS:", text, name)
                self.assertIn("EVIDENCE:", text, name)
        for name in GUIDES:
            text = _read("guides/%s.md" % name)
            for phrase in ("STATUS:", "EVIDENCE:", "REVIEW: PASS", "PLAN: READY"):
                self.assertNotIn(phrase, text, name)

    def test_planner_and_reviewer_both_check_first_starts(self):
        for name in ("plan", "plan-review"):
            text = _read("guides/%s.md" % name)
            self.assertIn("--width", text)
            self.assertIn("serial", text)
            self.assertIn("starts", text)

    def test_the_plan_guide_holds_rule_14(self):
        text = _read("guides/plan.md")
        self.assertIn("14. **No ticket text sets a ticket status other than `open` or `resolved`", text)


if __name__ == "__main__":
    unittest.main()
