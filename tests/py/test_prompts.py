import os
import sys
import tempfile
import shlex
import unittest
from pathlib import Path

import helpers

sys.path.insert(0, str(helpers.ROOT))
from feature_flow.conductor import codehash, prompts  # the package under test, from this checkout

GUIDE = "Run `python3 scripts/flow-status.py <feature> --next` for <feature>."
ROLE = "Planner: `python3 scripts/flow-status.py <feature> --check`."


class PromptFolderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cwd = os.getcwd()
        self.addCleanup(os.chdir, self.cwd)
        self.root = Path(self.tmp.name).resolve()

    def tree(self, base):
        for folder, names in (("guides", ("build.md", "plan.md")), ("agents", ("ticket-builder.md", "feature-planner.md"))):
            (base / folder).mkdir(parents=True)
            for name in names:
                (base / folder / name).write_text(GUIDE if folder == "guides" else ROLE, encoding="utf-8")
        (base / "scripts").mkdir()
        return base / "scripts"

    def build(self, scripts):
        return prompts.build("build", scripts, "demo", "plans/demo/tasks/01-a.md", "01", "abc")

    def test_build_points_at_the_scripts_folder_that_is_running(self):
        scripts = self.tree(self.root / "home")
        repo = self.root / "repo"
        repo.mkdir()
        os.chdir(repo)
        text = self.build(scripts)
        self.assertIn("python3 %s/flow-status.py demo --next" % scripts.as_posix(), text)
        self.assertNotIn("python3 scripts/", text)

    def test_plan_rewrites_the_role_too(self):
        scripts = self.tree(self.root / "home")
        os.chdir(self.root)
        text = prompts.plan("plan", scripts, "demo", "draft", "brief")
        self.assertIn("python3 %s/flow-status.py <feature> --check" % scripts.as_posix(), text)
        self.assertNotIn("python3 scripts/", text)

    def test_a_path_with_shell_characters_is_quoted(self):
        scripts = self.tree(self.root / "a$(x);`y`'z")
        text = self.build(scripts)
        self.assertNotIn("python3 scripts/", text)
        self.assertIn("python3 " + shlex.quote(scripts.as_posix() + "/flow-status.py") + " demo --next", text)

    def test_the_planner_templates_point_at_the_home_guides(self):
        scripts = self.tree(self.root / "home")
        (scripts.parent / "guides" / "plan.md").write_text("Use [templates/spec.md](templates/spec.md).", encoding="utf-8")
        text = prompts.plan("plan", scripts, "demo", "draft", "brief")
        self.assertIn("templates/spec.md (`%s/guides/templates/spec.md`)" % scripts.parent.as_posix(), text)
        self.assertNotIn("](templates/", text)

    def test_a_template_link_with_a_space_in_the_path_stays_one_destination(self):
        scripts = self.tree(self.root / "my home")
        (scripts.parent / "guides" / "plan.md").write_text("Use [t](templates/spec.md).", encoding="utf-8")
        text = prompts.plan("plan", scripts, "demo", "draft", "brief")
        self.assertIn("t (`%s/guides/templates/spec.md`)" % scripts.parent.as_posix(), text)

    def test_the_repo_install_points_at_its_own_guides_folder(self):
        repo = self.root / "repo"
        scripts = self.tree(repo)
        (repo / "guides" / "plan.md").unlink()  # an install has no guides/ beside scripts/
        guides = repo / ".feature-flow" / "guides"
        guides.mkdir(parents=True)
        (guides / "plan.md").write_text("Use [templates/spec.md](templates/spec.md).", encoding="utf-8")
        (repo / ".feature-flow" / "agents").mkdir()
        (repo / ".feature-flow" / "agents" / "feature-planner.md").write_text(ROLE, encoding="utf-8")
        old = os.getcwd()
        os.chdir(str(repo))
        try:
            text = prompts.plan("plan", Path("scripts"), "demo", "draft", "brief")
        finally:
            os.chdir(old)
        self.assertIn("templates/spec.md (`.feature-flow/guides/templates/spec.md`)", text)

    def test_odd_characters_in_the_path_stay_in_one_code_span(self):
        for name in ("a>b", "a#b%c", "a`b") if os.name != "nt" else ("a#b%c", "a`b"):   # Windows names cannot hold >
            scripts = self.tree(self.root / name)
            (scripts.parent / "guides" / "plan.md").write_text("Use [t](templates/spec.md).", encoding="utf-8")
            text = prompts.plan("plan", scripts, "demo", "draft", "brief")
            path = scripts.parent.as_posix() + "/guides/templates/spec.md"
            fence = "``" if "`" in name else "`"
            self.assertIn("t (%s%s%s)" % (fence, path, fence), text, name)

    def test_a_path_with_a_space_is_quoted(self):
        scripts = self.tree(self.root / "my home")
        os.chdir(self.root)
        text = self.build(scripts)
        self.assertIn("python3 '%s/flow-status.py' demo --next" % scripts.as_posix(), text)

    def test_the_repo_install_keeps_its_text(self):
        repo = self.root / "repo"
        repo.mkdir()
        scripts = self.tree(repo)
        os.chdir(repo)
        text = self.build(scripts)
        self.assertIn("python3 scripts/flow-status.py demo --next", text)
        self.assertIn(ROLE, text)
        self.assertNotIn(self.root.as_posix(), text)


class SinglePassTests(unittest.TestCase):
    def test_the_single_review_prompt_has_scope_quality_and_the_verdict_line(self):
        text = prompts.build("review-single", helpers.ROOT / "scripts", "demo", "plans/demo/tasks/01-a.md", "01", "abc")
        self.assertIn("(single pass)", text)
        self.assertIn("**Scope**", text)
        self.assertIn("missing handling at boundaries", text)
        self.assertIn("blocker, major or minor", text)
        # These are the reviewer's instructions, so pass criteria may follow the
        # final-line rule. Check the protocol itself, not its position in the guide.
        self.assertIn("The last line of your whole reply must be exactly `REVIEW: PASS` or `REVIEW: FAIL`, flush left", text)
        self.assertIn("no closing fence, no trailing note, no sign-off, nothing after it", text)
        self.assertIn("`^REVIEW: (PASS|FAIL)[[:space:]]*$`", text)

    def test_flow_code_changes_when_the_single_review_guide_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            for folder, name in (("guides", "review-single.md"), ("agents", "ticket-reviewer.md")):
                (base / folder).mkdir()
                (base / folder / name).write_text("one", encoding="utf-8")
            (base / "scripts").mkdir()
            before = codehash.flow_code(base / "scripts")[0]
            (base / "guides" / "review-single.md").write_text("two", encoding="utf-8")
            self.assertNotEqual(before, codehash.flow_code(base / "scripts")[0])


class ReplanBrainstormTests(unittest.TestCase):
    def test_a_replan_keeps_the_chosen_option_only_when_there_was_a_brainstorm(self):
        scripts = helpers.ROOT / "scripts"
        plain = prompts.replan(scripts, "f", "plans/f", ["plans/f/tasks/02-b.md", "plans/f/tasks/03-c.md"])
        self.assertNotIn("brainstorm.md", plain.split("---")[-1])
        kept = prompts.replan(scripts, "f", "plans/f", ["plans/f/tasks/02-b.md"], True)
        self.assertIn("`plans/f/brainstorm.md`: the folded tickets still build its Chosen option", kept)


class FullSuiteOwnerTests(unittest.TestCase):
    """The conductor owns the whole Test command: the build guide tells the builder to run only the tests its change
    touches, and a build prompt tells it to run the whole suite itself only when the gate is off."""

    def guide(self):
        return (helpers.ROOT / "guides" / "build.md").read_text(encoding="utf-8")

    def prompt(self, **kw):
        return prompts.build("build", helpers.ROOT / "scripts", "demo", "plans/demo/tasks/01-a.md", "01", "abc", **kw)

    def test_the_build_guide_leaves_the_whole_test_command_to_the_conductor(self):
        text = self.guide()
        self.assertIn("**The full suite is the conductor's, not yours.**", text)
        self.assertIn("Do not run the whole Test command", text)
        self.assertIn("`left to the conductor's gate`", text)
        self.assertNotIn("Run the whole Test command once, at the end, as Done when asks", text)

    def test_the_build_prompt_asks_for_a_handoff_line_in_the_answer(self):
        self.assertIn("Handoff:", self.prompt())

    def test_a_build_prompt_with_the_gate_on_says_nothing_more(self):
        self.assertNotIn(prompts.GATE_OFF, self.prompt())

    def test_a_build_prompt_with_the_gate_off_asks_for_the_whole_suite(self):
        self.assertIn(prompts.GATE_OFF, self.prompt(gate_on=False))

    def test_a_review_prompt_never_gets_the_note(self):
        text = prompts.build("review-single", helpers.ROOT / "scripts", "demo", "plans/demo/tasks/01-a.md", "01", "abc",
                             gate_on=False)
        self.assertNotIn(prompts.GATE_OFF, text)


if __name__ == "__main__":
    unittest.main()
