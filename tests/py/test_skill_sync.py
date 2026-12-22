"""Every copy of a skill or role is generated from its one source by tools/sync_skills.py."""

import importlib.util
import unittest

import helpers

spec = importlib.util.spec_from_file_location("sync_skills", str(helpers.ROOT / "tools" / "sync_skills.py"))
sync = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sync)


class GeneratedCopies(unittest.TestCase):
    def test_no_generated_copy_differs_from_what_the_script_writes(self):
        self.assertEqual(sync.drift(), [], "run: python tools/sync_skills.py")

    def test_the_script_covers_every_copy_of_the_skills_and_roles(self):
        want = sync.expected()
        for rel in ("adapters/codex/skywrights/SKILL.md", ".claude/skills/skywrights/SKILL.md",
                    ".agents/skills/skywrights/SKILL.md", ".agents/skills/skywrights/agents/openai.yaml",
                    ".claude/agents/ticket-builder.md", ".agents/flow-roles/ticket-builder.md"):
            self.assertIn(rel, want)

    def test_a_codex_rule_that_matches_nothing_stops_the_run(self):
        with self.assertRaises(SystemExit):
            sync.apply_rules({"SKILL.md": "one two"}, [("three", "four")])

    def test_a_codex_rule_that_matches_twice_stops_the_run(self):
        with self.assertRaises(SystemExit):
            sync.apply_rules({"SKILL.md": "one one", "other.md": "one"}, [("one", "two")])

    def test_rules_apply_to_the_file_that_holds_the_text(self):
        done = sync.apply_rules({"SKILL.md": "keep a", "more.md": "x b y"}, [("a", "A"), (" b ", " B ")])
        self.assertEqual(done, {"SKILL.md": "keep A", "more.md": "x B y"})


if __name__ == "__main__":
    unittest.main()
