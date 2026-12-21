"""What an agent call may do to the worktree and how long it may take: a read-only role that writes ends the step,
and a call past its limit is killed with its process group. Fake launchers only; no model runs."""

import shutil
import sys
import unittest

import helpers
from helpers import ROOT, Repo

sys.path.insert(0, str(ROOT))
from skywrights.commands import drive, launch

class Fake:
    """A launcher whose agent runs `code` as a python program."""
    name = "fake"

    def __init__(self, code):
        self.code = code

    def command(self, agent, prompt, top, reply, **kw):
        return [sys.executable, "-c", self.code]

    def reply(self, done, reply):
        return done.stdout


class Worktree(unittest.TestCase):
    def setUp(self):
        self.repo = Repo(tickets=())
        self.addCleanup(self.repo.close)
        self.top = self.repo.dir.resolve()
        shutil.copytree(str(ROOT / "agents"), str(self.top / "agents"))
        self.repo.commit("agents")

    def driver(self, launcher):
        return drive.Driver("f", self.top, None, launcher, helpers.pack({"trust": "a.b", "session": "s"}))

    def test_the_read_only_roles_are_found_from_their_role_files(self):
        for agent in ("ticket-reviewer", "flow-scout", "plan-reviewer", "flow-web"):
            self.assertTrue(launch.read_only_role(agent, self.top), agent)
        for agent in ("ticket-builder", "flow-tester", "feature-planner", "no-such-role"):
            self.assertFalse(launch.read_only_role(agent, self.top), agent)

    def test_a_reviewer_that_writes_a_file_stops_the_step_and_the_file_stays(self):
        driver = self.driver(Fake("open('stray.txt', 'w').write('x'); print('REVIEW: PASS')"))
        with self.assertRaises(drive.Wake) as caught:
            driver.start_all([("ticket-reviewer", "x")])
        self.assertEqual(caught.exception.reason, "stop")
        self.assertIn("ticket-reviewer is read only but changed the worktree (stray.txt)", caught.exception.text)
        self.assertTrue((self.top / "stray.txt").is_file())

    def test_a_reviewer_that_edits_a_tracked_file_or_commits_stops_the_step(self):
        for code, name in (("open('plans/f/spec.md', 'a').write('x')", "plans/f/spec.md"),
                           ("import subprocess; subprocess.run(['git', 'commit', '--allow-empty', '-qm', 'x'])", "HEAD")):
            with self.subTest(name):
                with self.assertRaises(drive.Wake) as caught:
                    self.driver(Fake(code)).start_all([("ticket-reviewer", "x")])
                self.assertIn(name, caught.exception.text)
                self.repo.git("reset", "-q", "--hard", "HEAD~1" if name == "HEAD" else "HEAD")

    def test_a_reviewer_that_changes_nothing_is_not_stopped(self):
        replies = self.driver(Fake("print('REVIEW: PASS')")).start_all([("ticket-reviewer", "x")])
        self.assertEqual(replies, ["REVIEW: PASS\n"])

    def test_a_change_that_was_there_before_the_reviewer_ran_is_not_blamed_on_it(self):
        (self.top / "mine.txt").write_text("before\n", encoding="utf-8")
        self.assertEqual(self.driver(Fake("print('ok')")).start_all([("ticket-reviewer", "x")]), ["ok\n"])
        with self.assertRaises(drive.Wake):
            self.driver(Fake("open('mine.txt', 'w').write('after')")).start_all([("ticket-reviewer", "x")])

    def test_the_engines_own_state_folder_is_not_a_change(self):
        code = "import os; os.makedirs('.skywrights/state', exist_ok=True); open('.skywrights/state/x', 'w').write('x')"
        self.driver(Fake(code)).start_all([("ticket-reviewer", "x")])

    def test_a_builder_may_write(self):
        replies = self.driver(Fake("open('new.py', 'w').write('x'); print('done')")).start_all([("ticket-builder", "x")])
        self.assertEqual(replies, ["done\n"])
        self.assertTrue((self.top / "new.py").is_file())


if __name__ == "__main__":
    unittest.main()
