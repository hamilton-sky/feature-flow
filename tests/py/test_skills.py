import unittest

import helpers

SKILLS = ("skills/feature-flow/SKILL.md", "adapters/codex/feature-flow/SKILL.md")


class SkillTextTests(unittest.TestCase):
    def test_both_skills_name_the_home_conductor_and_the_repo_one(self):
        for rel in SKILLS:
            text = (helpers.ROOT / rel).read_text(encoding="utf-8")
            self.assertIn(".feature-flow/scripts/flow.py", text, rel)
            self.assertIn("FEATURE_FLOW_HOME", text, rel)
            self.assertIn("unrelated `scripts/flow.py`", text, rel)
            self.assertIn("scripts/flow.py", text, rel)

    def test_routine_planning_has_one_chat_approval_in_both_adapters(self):
        for rel in SKILLS:
            with self.subTest(skill=rel):
                text = (helpers.ROOT / rel).read_text(encoding="utf-8")
                self.assertIn("one plan approval in chat", text)
                self.assertIn("without asking for a separate brief approval", text)
                self.assertIn("only after plan approval", text)
                self.assertIn("Only open a page when requested", text)
                for old in ("ask for both yeses", "second yes", "with the brief approval in chat",
                            "ask the user the form's questions", "or the brainstorm guide calls for one"):
                    self.assertNotIn(old, text)
                done = next(line for line in text.splitlines() if line.startswith("- `DONE "))
                self.assertIn("what changed", done)
                self.assertIn("checks", done)
                self.assertIn("optional", done)
                self.assertIn("--eval", done)
                self.assertNotIn('"ok" takes the guess', text)

    def test_the_shared_guides_keep_the_plan_boundary_and_optional_visuals(self):
        guide = (helpers.ROOT / "guides/brief.md").read_text(encoding="utf-8")
        self.assertIn("one plan approval", guide)
        self.assertIn("asked plan", guide)
        self.assertIn("mode-fit", guide)
        self.assertIn("On cancel", guide)
        self.assertIn("plan-accept", guide)
        self.assertNotIn("Approval 2", guide)
        brainstorm = (helpers.ROOT / "guides/brainstorm.md").read_text(encoding="utf-8")
        self.assertIn("in chat by default", brainstorm)
        self.assertIn("Only publish an artifact when the user requests one", brainstorm)
        self.assertNotIn("When you can publish an artifact", brainstorm)

    def test_both_skills_send_the_routine_run_to_drive(self):
        for rel in SKILLS:
            with self.subTest(skill=rel):
                text = (helpers.ROOT / rel).read_text(encoding="utf-8")
                for needle in ("feature-flow drive", ".feature-flow/state/handoff-<feature>.md", "WAKE", "FLOW_LAUNCHER=subagent"):
                    self.assertIn(needle, text)

    def test_the_codex_role_check_honors_the_home_override(self):
        text = (helpers.ROOT / "adapters/codex/feature-flow/SKILL.md").read_text(encoding="utf-8")
        self.assertIn("${FEATURE_FLOW_HOME:-$HOME/.feature-flow}/agents/", text)
        self.assertNotIn("check that `.agents/flow-roles/feature-planner.md`", text)  # the planner roles may be in the home too


if __name__ == "__main__":
    unittest.main()
