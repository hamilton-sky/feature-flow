"""The `Python:` line of commands.md: the interpreter the prompts' script commands run with.

prompts._runner and phases.base.lane_runner rewrite `python3 scripts/<name>` through one helper,
prompts.point_scripts, which takes the interpreter from that line. Without it the word stays python3.
"""

import os
import shlex
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

import helpers
from helpers import ROOT, Repo

sys.path.insert(0, str(helpers.ROOT))
from feature_flow.conductor import prompts  # the package under test, from this checkout
from feature_flow.conductor.phases import base

PYTHON = '"%s"' % sys.executable
CHECK = "```check\n$ %s -c \"print('fine')\"\nprints fine\n```\n\n" % PYTHON
TEXT = "Run `python3 scripts/flow-status.py f --next`, then `python3 -m unittest`."


class WordTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.commands = Path(self.tmp.name) / "commands.md"

    def test_python3_without_the_line_or_the_file(self):
        self.assertEqual(prompts.python_word(self.commands), "python3")
        self.commands.write_text("# Commands: f\n\nTest: `x`\nPython: `<the interpreter>`\n", encoding="utf-8")
        self.assertEqual(prompts.python_word(self.commands), "python3")

    def test_the_line_names_it(self):
        self.commands.write_text("# Commands: f\n\nPython: `python`\n", encoding="utf-8")
        self.assertEqual(prompts.python_word(self.commands), "python")

    def test_the_template_offers_the_line(self):
        template = (ROOT / "guides" / "templates" / "commands.md").read_text(encoding="utf-8")
        self.assertIn("\nPython: `<", template)


class RewriteTests(unittest.TestCase):
    def test_the_repo_s_own_scripts_keep_their_text_with_python3(self):
        self.assertEqual(prompts.point_scripts(TEXT, None, "python3"), TEXT)

    def test_the_repo_s_own_scripts_get_the_word(self):
        self.assertEqual(prompts.point_scripts(TEXT, None, "python"),
                         "Run `python scripts/flow-status.py f --next`, then `python3 -m unittest`.")

    def test_another_scripts_folder_gets_the_word_and_the_path(self):
        folder = Path(tempfile.gettempdir()) / "home" / "scripts"
        text = prompts.point_scripts(TEXT, folder, "python")
        self.assertIn("`python %s f --next`" % shlex.quote(folder.absolute().as_posix() + "/flow-status.py"), text)
        self.assertIn("python3 -m unittest", text)  # only script commands change

    def test_runner_and_lane_runner_share_the_rewrite(self):
        folder = Path(tempfile.gettempdir()) / "lane-home" / "scripts"
        for word in ("python3", "python", "py -3"):
            self.assertEqual(base.lane_runner(TEXT, folder, word), prompts.point_scripts(TEXT, folder, word))
            self.assertEqual(prompts._runner(TEXT, folder, word), prompts.point_scripts(TEXT, folder, word))

    def test_a_lane_rewrites_text_prompts_already_gave_the_word(self):
        folder = Path(tempfile.gettempdir()) / "lane-home" / "scripts"
        once = prompts.point_scripts(TEXT, None, "python")
        self.assertEqual(base.lane_runner(once, folder, "python"), prompts.point_scripts(TEXT, folder, "python"))


class DriveTests(unittest.TestCase):
    """The build prompt the conductor hands out, with the real guides and roles."""

    def build_prompt(self, python_line, scripts_elsewhere=False):
        repo = Repo(tickets=())
        self.addCleanup(repo.close)
        for folder in ("agents", "guides"):
            shutil.copytree(str(ROOT / folder), str(repo.path(folder)))
        repo.path("plans/f/commands.md").write_text(
            "# Commands: f\n\nSmoke: `%s -c \"pass\"`\nTest: `%s -c \"pass\"`\n%s" % (PYTHON, PYTHON, python_line),
            encoding="utf-8")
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
        return repo.flow("prompt", **env)[1]

    def test_the_line_reaches_the_build_prompt(self):
        text = self.build_prompt("Python: `python`\n")
        # the scripts folder is written as scripts/ or, where the temp path does not match the working folder
        # (Windows), as its absolute path
        self.assertRegex(text, r"`python (\S*/)?scripts/flow-status\.py f --next`")
        self.assertNotRegex(text, r"python3 (\S*/)?scripts/flow-status\.py")

    def test_without_the_line_the_prompt_says_python3(self):
        text = self.build_prompt("")
        self.assertRegex(text, r"`python3 (\S*/)?scripts/flow-status\.py f --next`")


if __name__ == "__main__":
    unittest.main()
