import unittest

import helpers

ROOT = helpers.ROOT

ROLE_FILES = ("ticket-builder", "ticket-reviewer", "flow-tester", "flow-scout", "flow-web", "flow-architect",
              "flow-designer", "flow-po", "flow-advisor", "feature-planner", "plan-reviewer", "flow-lens",
              "flow-skeptic")
# the guides that end an agent's reply, and the old last line each keeps
GUIDES = {"build": None, "review": "REVIEW: PASS", "review-quality": "REVIEW: PASS", "review-single": "REVIEW: PASS",
          "review-feature": "REVIEW: PASS", "test": None, "plan": "PLAN: READY", "plan-review": "PLAN-REVIEW: PASS",
          "replan": "PLAN: READY"}


def _read(path):
    return (ROOT / path).read_text(encoding="utf-8")


class RolesContractTests(unittest.TestCase):
    def test_every_role_file_names_status_and_evidence(self):
        for name in ROLE_FILES:
            text = _read("agents/%s.md" % name)
            self.assertIn("STATUS:", text, name)
            self.assertIn("EVIDENCE:", text, name)

    def test_every_guide_that_ends_a_reply_shows_the_contract_and_its_old_last_line(self):
        for name, old in GUIDES.items():
            text = _read("guides/%s.md" % name)
            self.assertIn("STATUS:", text, name)
            self.assertIn("EVIDENCE:", text, name)
            if old:
                self.assertIn(old, text, name)
                self.assertLess(text.index("STATUS:"), text.rindex(old), name)

    def test_the_plan_guide_holds_rule_14(self):
        text = _read("guides/plan.md")
        self.assertIn("14. **No ticket text sets a ticket status other than `open` or `resolved`", text)

    def test_the_plan_guide_reply_puts_status_above_the_plan_line(self):
        text = _read("guides/plan.md")
        reply = text[text.index("## Step 6: Reply"):]
        self.assertLess(reply.index("STATUS: done"), reply.index("EVIDENCE:"))
        self.assertLess(reply.index("EVIDENCE:"), reply.index("PLAN: READY"))


if __name__ == "__main__":
    unittest.main()
