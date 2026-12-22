"""What an agent call may do to the worktree and how long it may take: a read-only role that writes ends the step,
and a call past its limit is killed with its process group. Fake launchers only; no model runs."""

import os
import shutil
import sys
import time
import unittest

import helpers
from helpers import ROOT, Repo

sys.path.insert(0, str(ROOT))
from skywrights.commands import run_loop as drive, drive_session, launch
from skywrights.plan import modes


def unix(replies):
    """The replies with Windows line ends turned into plain ones: a child's print writes CRLF there, and start_all keeps the bytes."""
    return [reply.replace("\r\n", "\n") for reply in replies]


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
        self.assertEqual(unix(replies), ["REVIEW: PASS\n"])

    def test_a_change_that_was_there_before_the_reviewer_ran_is_not_blamed_on_it(self):
        (self.top / "mine.txt").write_text("before\n", encoding="utf-8")
        self.assertEqual(unix(self.driver(Fake("print('ok')")).start_all([("ticket-reviewer", "x")])), ["ok\n"])
        with self.assertRaises(drive.Wake):
            self.driver(Fake("open('mine.txt', 'w').write('after')")).start_all([("ticket-reviewer", "x")])

    def test_the_engines_own_state_folder_is_not_a_change(self):
        code = "import os; os.makedirs('.skywrights/state', exist_ok=True); open('.skywrights/state/x', 'w').write('x')"
        self.driver(Fake(code)).start_all([("ticket-reviewer", "x")])

    def test_a_builder_may_write(self):
        replies = self.driver(Fake("open('new.py', 'w').write('x'); print('done')")).start_all([("ticket-builder", "x")])
        self.assertEqual(unix(replies), ["done\n"])
        self.assertTrue((self.top / "new.py").is_file())


class AgentTimeout(unittest.TestCase):
    def setUp(self):
        self.repo = Repo(tickets=())
        self.addCleanup(self.repo.close)
        self.top = self.repo.dir.resolve()
        self.plan = self.top / "plans" / "f"

    def seconds(self, commands="", **env):
        (self.plan / "commands.md").write_text("# Commands: f\n\n" + commands, encoding="utf-8")
        return drive_session.agent_timeout(helpers.pack(env), self.top, "f")

    def test_each_mode_has_its_default_in_minutes(self):
        for mode, minutes in (("fix", 30), ("small", 30), ("feature", 45), ("explore", 45), ("careful", 60)):
            self.assertEqual(self.seconds("Mode: `%s`\n" % mode), minutes * 60, mode)
            self.assertEqual(modes.AGENT_MINUTES[mode] * 60, minutes * 60, mode)

    def test_a_plan_with_no_mode_gets_the_feature_default(self):
        self.assertEqual(self.seconds(), 45 * 60)

    def test_the_commands_line_replaces_the_mode_default(self):
        self.assertEqual(self.seconds("Mode: `careful`\nAgent timeout: `7`\n"), 7 * 60)
        self.assertEqual(self.seconds("Agent timeout: 12\n"), 12 * 60)

    def test_the_project_commands_file_is_used_when_the_plan_has_none(self):
        (self.plan / "commands.md").unlink()
        (self.top / ".skywrights").mkdir()
        (self.top / ".skywrights" / "commands.md").write_text("Agent timeout: 9\n", encoding="utf-8")
        self.assertEqual(drive_session.agent_timeout(helpers.pack({}), self.top, "f"), 9 * 60)

    def test_a_bad_value_names_the_line(self):
        for bad in ("0", "soon", "-3", "1.5"):
            with self.assertRaisesRegex(ValueError, "Agent timeout"):
                self.seconds("Agent timeout: %s\n" % bad)
        with self.assertRaisesRegex(ValueError, "agent_timeout"):
            self.seconds(agent_timeout="0")

    def test_the_private_value_is_seconds_and_wins_over_the_line(self):
        self.assertEqual(self.seconds("Agent timeout: 9\n", agent_timeout="3"), 3)

    def test_drive_kills_the_whole_process_group_of_a_slow_agent(self):
        pid = self.top / "pid.txt"
        code = ("import os, subprocess, sys, time\n"
                "kid = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
                "open(%r, 'w').write(str(kid.pid))\ntime.sleep(60)\n" % str(pid))
        driver = drive.Driver("f", self.top, None, Fake(code),
                              helpers.pack({"trust": "a.b", "session": "s", "agent_timeout": "2"}))
        with self.assertRaises(drive.Wake) as caught:
            driver.start_all([("ticket-builder", "x")])
        self.assertEqual(caught.exception.reason, "time")
        self.assertIn("did not finish in 2 seconds", caught.exception.text)
        kid = int(pid.read_text())
        for _ in range(50):
            try:
                os.kill(kid, 0)
            except OSError:
                break
            time.sleep(0.1)
        else:
            self.fail("the agent's own child is still running")

    def test_a_time_wake_exits_14_for_a_ci_driver(self):
        from skywrights.infra import exits

        self.assertEqual(exits.BY_REASON["time"], 14)


if __name__ == "__main__":
    unittest.main()
