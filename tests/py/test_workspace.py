"""The Workspace a phase works in: the main worktree (the Conductor itself). Its state view keeps the run's keys
plain, and prompts read guides and roles from the top they are given. Run in process on throwaway repos."""

import os
import sys
import tempfile
import unittest
from pathlib import Path

import helpers

sys.path.insert(0, str(helpers.ROOT))
from skywrights.conductor import prompts  # the package under test, from this checkout
from skywrights.conductor.workspace import Workspace
from test_schedulers import Run

T = "plans/f/tasks/01-a.md"


class NestedProject(unittest.TestCase):
    def test_sibling_change_runs_its_required_check_during_a_nested_build(self):
        repo = helpers.Repo()
        self.addCleanup(repo.close)
        web = repo.path("web")
        web.mkdir()
        repo.path("plans").rename(web / "plans")
        repo.dir, repo.script = web, "../scripts/flow.py"
        ticket = repo.path(T)
        ticket.write_text(ticket.read_text(encoding="utf-8").replace(
            "Type: task", "Type: task\nTouches: web/\nLevel: 2"), encoding="utf-8")
        repo.path("plans/f/commands.md").write_text(
            'Test: "%s" -c "pass"\nCheck backend/: "%s" -c "raise SystemExit(2)"\n'
            % (sys.executable, sys.executable), encoding="utf-8")
        repo.commit("nested plan")
        self.assertTrue(repo.flow("next")[1].startswith("BUILD "))
        repo.path("../backend").mkdir()
        repo.path("../backend/service").write_text("sibling change", encoding="utf-8")
        repo.resolve(T)
        self.assertTrue(repo.flow("next")[1].startswith("BUILD "))
        self.assertIn("Check backend/ failed", ticket.read_text(encoding="utf-8"))


class Kinds(unittest.TestCase):
    def test_the_conductor_is_the_main_worktree(self):
        run = Run(self, {"01-a": ()})
        c = run.c
        self.assertIsInstance(c, Workspace)
        self.assertEqual((c.lane, c.top), (0, run.c.top))

    def test_the_run_keeps_its_keys_plain(self):
        run = Run(self, {"01-a": ()})
        run.c.st["phase"] = "review"
        run.c.st["owner"] = "x"
        self.assertEqual((run.c.all.get("phase"), run.c.all.get("owner")), ("review", "x"))
        self.assertFalse([k for k in run.c.all if k.startswith("L")])


class PromptTop(unittest.TestCase):
    """The prompt functions take the main worktree's top; "." (the working folder) when none is given."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        self.root = Path(tmp.name).resolve()
        self.scripts = self.root / "home" / "scripts"
        self.scripts.mkdir(parents=True)
        self.top = self.root / "top"
        self.lane = self.root / "lane"
        for where in (self.top, self.lane):
            for folder, name in (("guides", "build.md"), ("agents", "ticket-builder.md"), ("guides", "debug.md")):
                (where / ".skywrights" / folder).mkdir(parents=True, exist_ok=True)
                (where / ".skywrights" / folder / name).write_text(
                    "%s %s\n" % (folder, where.name), encoding="utf-8")
        os.chdir(str(self.lane))

    def test_find_file_reads_from_the_top_it_is_given(self):
        self.assertEqual(prompts.find_file(self.scripts, "guides", "build.md", top=str(self.top)),
                         self.top / ".skywrights" / "guides" / "build.md")

    def test_find_file_keeps_its_three_argument_form(self):
        self.assertEqual(prompts.find_file(self.scripts, "guides", "build.md").resolve(),
                         self.lane / ".skywrights" / "guides" / "build.md")

    def test_build_reads_the_guide_and_the_role_from_the_top(self):
        text = prompts.build("build", self.scripts, "f", T, "01", "abc", retry=True, top=str(self.top))
        self.assertIn("guides top", text)
        self.assertIn("agents top", text)
        self.assertNotIn("guides lane", text)
        self.assertNotIn("agents lane", text)

    def test_role_reads_from_the_top(self):
        self.assertEqual(prompts.role(self.scripts, "ticket-builder.md", top=str(self.top)), "agents top")

    def test_no_module_global_says_where_the_repo_is(self):
        self.assertNotIn("REPO", vars(prompts))
