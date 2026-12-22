import re
import unittest

import helpers

SKILLS = ("skills/skywrights/SKILL.md", "adapters/codex/skywrights/SKILL.md")


def whole_skill(rel):
    """SKILL.md and the reference files next to it, which it links and Claude reads when it needs them."""
    folder = (helpers.ROOT / rel).parent
    others = sorted(path for path in folder.glob("*.md") if path.name != "SKILL.md")
    return "\n".join(path.read_text(encoding="utf-8") for path in [folder / "SKILL.md"] + others)


class SkillTextTests(unittest.TestCase):
    def test_both_skills_name_the_home_conductor_and_the_repo_one(self):
        for rel in SKILLS:
            text = (helpers.ROOT / rel).read_text(encoding="utf-8")
            self.assertIn(".skywrights/scripts/flow.py", text, rel)
            self.assertIn("SKYWRIGHTS_HOME", text, rel)
            self.assertIn("unrelated `scripts/flow.py`", text, rel)
            self.assertIn("scripts/flow.py", text, rel)

    def test_routine_planning_has_one_chat_approval_in_both_adapters(self):
        for rel in SKILLS:
            with self.subTest(skill=rel):
                text = whole_skill(rel)
                self.assertIn("one plan approval in chat", text)
                self.assertIn("without asking for a separate brief approval", text)
                self.assertIn("only after plan approval", text)
                for old in ("ask for both yeses", "second yes", "with the brief approval in chat",
                            "ask the user the form's questions", "or the brainstorm guide calls for one"):
                    self.assertNotIn(old, text)
                done = next(line for line in text.splitlines() if line.startswith("- `0`: done"))
                self.assertIn("what changed", done)
                self.assertIn("checks", done)
                self.assertIn("optional", done)
                self.assertIn("--eval", done)
                self.assertNotIn('"ok" takes the guess', text)

    def test_the_body_links_every_reference_file_next_to_it_and_they_all_exist(self):
        for rel in SKILLS:
            with self.subTest(skill=rel):
                folder = (helpers.ROOT / rel).parent
                body = (folder / "SKILL.md").read_text(encoding="utf-8")
                names = sorted(path.name for path in folder.glob("*.md") if path.name != "SKILL.md")
                self.assertTrue(names)
                linked = sorted(set(re.findall(r"`(?:\$\{CLAUDE_SKILL_DIR\}/)?([\w-]+\.md)` \(next to this file\)", body)))
                self.assertEqual(linked, names)

    def test_the_shared_guides_keep_the_plan_boundary_and_chat_options(self):
        guide = (helpers.ROOT / "guides/brief.md").read_text(encoding="utf-8")
        self.assertIn("one plan approval", guide)
        self.assertIn("asked plan", guide)
        self.assertIn("mode-fit", guide)
        self.assertIn("On cancel", guide)
        self.assertIn("plan-accept", guide)
        self.assertNotIn("Approval 2", guide)
        brainstorm = (helpers.ROOT / "guides/brainstorm.md").read_text(encoding="utf-8")
        self.assertIn("in chat by default", brainstorm)
        self.assertNotIn("When you can publish an artifact", brainstorm)

    def test_both_skills_wrap_run_with_its_exit_codes_answers_and_approvals(self):
        for rel in SKILLS:
            with self.subTest(skill=rel):
                text = (helpers.ROOT / rel).read_text(encoding="utf-8")
                for needle in ("skywrights run --plan plans/<feature>", "--dry-run", "--approve <digest>", "PROGRESS",
                               "--resume <feature> --answer", "--resume <feature> --amend --dry-run",
                               "--amend --approve <digest>", "--resume <feature> --repair",
                               "skywrights run [--ci] --resume <feature>", ".skywrights/state/handoff-<feature>.md",
                               ".skywrights/state/spawn-<feature>.json", "Never approve a digest", "only on their yes",
                               "`--ci`", "Every resume repeats", "a bare resume is refused"):
                    self.assertIn(needle, text)
                for code in ("0", "10", "11", "12", "13`, `14`, `15", "16", "17", "18"):
                    self.assertIn("- `%s`:" % code, text)
                for gone in ("skywrights drive", "--start", "--from-state", "--print-timeout", "WAKE", "lanes.md", "block-flow.md"):
                    self.assertNotIn(gone, whole_skill(rel))

    def test_the_skill_body_stays_thin(self):
        for rel in SKILLS:
            with self.subTest(skill=rel):
                body = (helpers.ROOT / rel).read_text(encoding="utf-8")
                self.assertLess(len(body.split()) * 1.33, 2000)

    def test_the_codex_role_check_honors_the_home_override(self):
        text = (helpers.ROOT / "adapters/codex/skywrights/SKILL.md").read_text(encoding="utf-8")
        self.assertIn("${SKYWRIGHTS_HOME:-$HOME/.skywrights}/agents/", text)
        self.assertNotIn("check that `.agents/flow-roles/feature-planner.md`", text)  # the planner roles may be in the home too


def frontmatter(path):
    """The key: value lines of a file's frontmatter, with a list value as a list of its `- item` lines."""
    lines = path.read_text(encoding="utf-8").replace("\r\n", "\n").split("\n")
    assert lines[0] == "---", path
    end = lines.index("---", 1)
    found, key = {}, None
    for line in lines[1:end]:
        item = re.match(r"^- (.+)$", line)
        if item and key:
            found[key].append(item.group(1))
            continue
        pair = re.match(r"^([\w-]+):\s*(.*)$", line)
        if pair:
            key = pair.group(1)
            found[key] = [] if pair.group(2) == "" else pair.group(2)
    return found


class FrontmatterTests(unittest.TestCase):
    def test_the_claude_skill_has_the_frontmatter_claude_code_reads(self):
        head = frontmatter(helpers.ROOT / "skills/skywrights/SKILL.md")
        self.assertEqual(head["name"], "skywrights")
        self.assertTrue(head["description"].startswith("Use to "))
        self.assertLess(len(head["description"]), 1536)
        self.assertEqual(head["disable-model-invocation"], "true")
        hint = head["argument-hint"]
        for word in ("[feature]", "brainstorm", "fix", "small|feature|careful|explore", "auto|agent"):
            self.assertIn(word, hint)

    def test_the_codex_skill_header_holds_only_a_name_and_a_description(self):
        head = frontmatter(helpers.ROOT / "adapters/codex/skywrights/SKILL.md")
        self.assertEqual(sorted(head), ["description", "name"])

    def test_codex_never_picks_the_skill_by_itself_and_names_current_modes(self):
        for rel in ("adapters/codex/skywrights/agents/openai.yaml", ".agents/skills/skywrights/agents/openai.yaml"):
            text = (helpers.ROOT / rel).read_text(encoding="utf-8")
            self.assertRegex(text, r"policy:\s+allow_implicit_invocation: false")
            prompt = re.search(r"default_prompt: \"([^\"]*)\"", text).group(1)
            self.assertTrue(prompt.startswith("Use $skywrights"))
            self.assertNotRegex(prompt, r"\bfast\b")
            self.assertNotIn("[show]", prompt)

    def test_every_role_has_a_name_a_short_description_and_a_tools_allowlist(self):
        roles = sorted((helpers.ROOT / "agents").glob("*.md"))
        self.assertTrue(roles)
        for path in roles:
            with self.subTest(role=path.name):
                head = frontmatter(path)
                self.assertEqual(head["name"], path.stem)
                self.assertTrue(0 < len(head["description"]) <= 300)
                self.assertIsInstance(head["tools"], list)
                self.assertTrue(head["tools"])
                self.assertEqual(len(set(head["tools"])), len(head["tools"]))


if __name__ == "__main__":
    unittest.main()
