"""The `Rules:` line of commands.md: repo files (standards, architecture rules) the builder and the reviewer read.

The conductor names them in the build and review prompts, a reviewer cites the rule behind each finding (or
`no rule`), and `--lint` warns about a listed file that does not exist. Without the line nothing changes.
"""

import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

import helpers
from helpers import ROOT, Repo

sys.path.insert(0, str(helpers.ROOT))
from feature_flow.conductor import prompts  # the package under test, from this checkout
from feature_flow.plan import status, tickets

PYTHON = '"%s"' % sys.executable
CHECK = "```check\n$ %s -c \"print('fine')\"\nprints fine\n```\n\n" % PYTHON
NOTE = "commands.md's `Rules:` line"


class Out:
    def __init__(self):
        self.text = ""

    def write(self, text):
        self.text += text


class ParseTests(unittest.TestCase):
    def test_the_line_is_split_on_commas_and_spaces(self):
        text = "# Commands: f\n\nRules: `docs/standards.md, docs/architecture.md  CONTRIBUTING.md`\n"
        self.assertEqual(tickets.rules_paths(text), ["docs/standards.md", "docs/architecture.md", "CONTRIBUTING.md"])

    def test_no_line_and_the_template_placeholder_name_nothing(self):
        self.assertEqual(tickets.rules_paths("# Commands: f\n\nTest: `x`\n"), [])
        template = (ROOT / "guides" / "templates" / "commands.md").read_text(encoding="utf-8")
        self.assertIn("\nRules: `<", template)
        self.assertEqual(tickets.rules_paths(template), [])


class NoteTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.commands = Path(self.tmp.name) / "commands.md"

    def test_no_line_no_note(self):
        self.commands.write_text("# Commands: f\n\nTest: `x`\n", encoding="utf-8")
        for word in ("build", "review", "review-quality", "review-single", "review-feature"):
            self.assertEqual(prompts.rules_note(self.commands, word), "")
        self.assertEqual(prompts.rules_note(Path(self.tmp.name) / "missing.md", "build"), "")

    def test_runtime_reminder_without_rules(self):
        self.commands.write_text("Preflight: ./check-node-version\n", encoding="utf-8")
        for word in ("build", "review", "review-feature"):
            note = prompts.rules_note(self.commands, word)
            self.assertIn("Preflight", note)
            self.assertIn(str(self.commands), note)

    def test_the_builder_is_told_to_read_and_follow_them(self):
        self.commands.write_text("Rules: `docs/standards.md, docs/arch.md`\n", encoding="utf-8")
        note = prompts.rules_note(self.commands, "build")
        self.assertIn("`docs/standards.md`, `docs/arch.md`", note)
        self.assertIn("follow them", note)
        self.assertNotIn("finding", note)

    def test_a_reviewer_cites_a_rule_or_no_rule_and_keeps_every_real_finding(self):
        self.commands.write_text("Rules: `docs/standards.md`\n", encoding="utf-8")
        for word in ("review", "review-quality", "review-single", "review-feature", "review-checkpoint"):
            note = prompts.rules_note(self.commands, word)
            self.assertIn("`docs/standards.md`", note)
            self.assertIn("(rule: <file>: <the rule>)", note)
            self.assertIn("(no rule)", note)
            self.assertIn("Never drop a real finding", note)


class GuideTests(unittest.TestCase):
    def test_the_build_guide_and_the_builder_read_the_rules(self):
        for rel in ("guides/build.md", "agents/ticket-builder.md"):
            self.assertIn("`Rules:` line", (ROOT / rel).read_text(encoding="utf-8"), rel)

    def test_every_review_guide_and_the_reviewer_cite_a_rule_or_no_rule(self):
        for rel in ("guides/review.md", "guides/review-single.md", "guides/review-quality.md",
                    "guides/review-feature.md", "agents/ticket-reviewer.md"):
            text = (ROOT / rel).read_text(encoding="utf-8")
            self.assertIn("`Rules:` line", text, rel)
            self.assertIn("no rule", text, rel)
            self.assertIn("Never drop a real finding", text, rel)


class LintTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cwd = os.getcwd()
        os.chdir(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(os.chdir, self.cwd)
        Path("plans/f/tasks").mkdir(parents=True)
        Path("plans/f/tasks/01-a.md").write_text(
            "# T\n\nType: task\nStatus: open\nBlocked by: —\nTest first: no\nLevel: 2\n\nbody\n\n## Done when\n\n- x\n"
            "\n```check\n$ true\n```\n", encoding="utf-8")
        Path("docs").mkdir()
        Path("docs/standards.md").write_text("# Standards\n", encoding="utf-8")

    def lint(self, rules_line):
        Path("plans/f/commands.md").write_text("# Commands: f\n\nTest: `python3 -c pass`\n%s" % rules_line,
                                               encoding="utf-8")
        out = Out()
        code = status.run(["f", "--lint"], out, Out())
        return code, out.text

    def test_a_missing_rule_file_warns_without_failing(self):
        code, text = self.lint("Rules: `docs/standards.md, docs/missing.md`\n")
        self.assertEqual(code, 0, text)
        self.assertIn("warning: commands.md Rules: names `docs/missing.md`, which does not exist here", text)
        self.assertNotIn("docs/standards.md", text)

    def test_no_line_no_warning(self):
        code, text = self.lint("")
        self.assertEqual(code, 0, text)
        self.assertNotIn("Rules", text)


class DriveTests(unittest.TestCase):
    """The prompts the conductor hands out, with the real guides and roles."""

    def run_to_review(self, rules_line):
        repo = Repo(tickets=())
        self.addCleanup(repo.close)
        for folder in ("agents", "guides"):
            shutil.copytree(str(ROOT / folder), str(repo.path(folder)))
        repo.path("docs").mkdir()
        repo.path("docs/standards.md").write_text("# Standards\n\n- No print in library code.\n", encoding="utf-8")
        repo.path("plans/f/commands.md").write_text(
            "# Commands: f\n\nMode: `careful`\nSmoke: `%s -c \"pass\"`\nTest: `%s -c \"pass\"`\n%s"
            % (PYTHON, PYTHON, rules_line), encoding="utf-8")
        repo.path("plans/f/tasks/01-a.md").write_text(
            "# A\n\nType: task\nStatus: open\nBlocked by: —\nTest first: no\nLevel: 2\n\nbody\n\n## Done when\n\n"
            "- x\n\n" + CHECK + "## Answer\n", encoding="utf-8")
        repo.commit("plan")
        env = {"FLOW_TICKETS_PER_SESSION": "99"}
        rc, out = repo.flow("start", **env)
        self.assertEqual(rc, 0, out)
        env["FLOW_SESSION"] = out.split()[1]
        rc, out = repo.flow("next", **env)
        self.assertTrue(out.startswith("BUILD"), out)
        build = repo.flow("prompt", **env)[1]
        repo.path("a.txt").write_text("a\n", encoding="utf-8")
        repo.set_status("plans/f/tasks/01-a.md", "resolved")
        repo.commit("feat: 01")
        rc, out = repo.flow("next", **env)
        self.assertTrue(out.startswith("REVIEW"), out)
        review = repo.flow("prompt", **env)[1]
        return build, review

    def test_the_rules_reach_the_builder_and_the_reviewer(self):
        build, review = self.run_to_review("Rules: `docs/standards.md`\n")
        self.assertIn(NOTE + "): `docs/standards.md`. Read each of them before you change code", build)
        self.assertIn(NOTE + "): `docs/standards.md`. Read each of them before you judge", review)
        self.assertIn("`(no rule)`", review)

    def test_without_the_line_the_prompts_carry_no_note(self):
        build, review = self.run_to_review("")
        self.assertNotIn(NOTE + "):", build)
        self.assertNotIn(NOTE + "):", review)


if __name__ == "__main__":
    unittest.main()
