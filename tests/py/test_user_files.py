"""A run never deletes work it does not own: reset drops only clean lane worktrees and the plan's own ticket branches
(ff/<feature>/<NN>), and refuses before changing anything when a lane holds uncommitted work; the test-first red run
works in a throwaway worktree, so files written in the working copy while it runs are left alone."""

import os
import sys
import unittest

from helpers import ROOT, Repo

sys.path.insert(0, str(ROOT))

from feature_flow.conductor import lanes
from feature_flow.verify import proof


def py(code):
    return '"%s" -c "%s"' % (sys.executable, code)


class chdir:
    def __init__(self, path):
        self.path, self.old = str(path), None

    def __enter__(self):
        self.old = os.getcwd()
        os.chdir(self.path)

    def __exit__(self, *exc):
        os.chdir(self.old)


class ResetKeepsWork(unittest.TestCase):
    """FF-01."""

    def setUp(self):
        self.repo = Repo()
        self.addCleanup(self.repo.close)
        self.lane = lanes.lane_path(self.repo.dir, "f", 2)
        self.repo.git("branch", "ff/f/research")
        self.repo.git("worktree", "add", "-b", "ff/f/02", str(self.lane), "HEAD")

    def branches(self):
        return set(self.repo.git("branch", "--list", "ff/f/*").replace("*", "").replace("+", "").split())

    def test_an_untracked_draft_in_a_lane_stops_reset_before_it_changes_anything(self):
        self.repo.set_status("plans/f/tasks/01-a.md", "resolved")
        self.repo.commit("01 resolved")
        for num in (("01",), ()):
            with self.subTest(reset=num or "all"):
                draft = self.lane / "draft.txt"
                draft.write_text("unsaved draft", encoding="utf8")
                head = self.repo.head()
                rc, out = self.repo.flow("reset", *num)
                self.assertEqual(rc, 1, out)
                self.assertIn("draft.txt", out)
                self.assertTrue(draft.is_file())
                self.assertEqual(self.branches(), {"ff/f/02", "ff/f/research"})
                self.assertEqual(self.repo.head(), head)  # no ticket was reopened and committed
                draft.unlink()

    def test_a_modified_tracked_file_in_a_lane_stops_reset(self):
        (self.lane / "README.md").write_text("changed in the lane\n", encoding="utf8")
        rc, out = self.repo.flow("reset", "01")
        self.assertEqual(rc, 1, out)
        self.assertEqual((self.lane / "README.md").read_text(encoding="utf8"), "changed in the lane\n")

    def test_a_folder_that_is_not_a_worktree_stops_reset_and_stays(self):
        stray = lanes.folder(self.repo.dir, "f") / "notes"
        stray.mkdir()
        (stray / "keep.txt").write_text("mine", encoding="utf8")
        rc, out = self.repo.flow("reset", "01")
        self.assertEqual(rc, 1, out)
        self.assertIn("not a worktree", out)
        self.assertTrue((stray / "keep.txt").is_file())

    def test_reset_preserves_ignored_work_and_preexisting_ticket_branch(self):
        self.repo.git("branch", "ff/f/01")
        with self.repo.path(".git/info/exclude").open("a") as handle:
            handle.write("\nprivate.log\n")
        note = self.lane / "private.log"
        note.write_text("keep", encoding="utf8")
        rc, out = self.repo.flow("reset", "01")
        self.assertEqual(rc, 1, out)
        self.assertIn("ignored files", out)
        self.assertIn("private.log", out)
        self.assertEqual(note.read_text(), "keep")
        note.unlink()
        self.assertEqual(self.repo.flow("reset", "01")[0], 0)
        self.assertIn("ff/f/01", self.branches())

    def test_clean_lanes_go_and_unowned_branches_stay(self):
        rc, out = self.repo.flow("reset", "01")
        self.assertEqual(rc, 0, out)
        self.assertFalse(self.lane.exists())
        self.assertEqual(self.branches(), {"ff/f/02", "ff/f/research"})
        self.assertNotIn(str(self.lane), self.repo.git("worktree", "list"))

    def test_a_ticket_branch_with_unmerged_commits_is_named_with_its_tip(self):
        (self.lane / "work.txt").write_text("w", encoding="utf8")
        lanes.git_in(self.lane, "add", "work.txt")
        lanes.git_in(self.lane, "commit", "-q", "-m", "lane work")
        tip = lanes.git_in(self.lane, "rev-parse", "HEAD").stdout.strip()
        rc, out = self.repo.flow("reset")
        self.assertEqual(rc, 0, out)
        self.assertIn("ff/f/02", out)
        self.assertEqual(self.repo.git("rev-parse", "ff/f/02"), tip)

    def test_branches_keeps_only_ticket_numbers(self):
        self.repo.git("branch", "ff/f/7x")
        self.repo.git("branch", "ff/f/09")
        self.assertEqual(lanes.branches(self.repo.dir, "f"), ["ff/f/02", "ff/f/09"])
        self.assertEqual(lanes.branches(self.repo.dir, "f", {"01", "02"}), ["ff/f/02"])


class RedRunKeepsFiles(unittest.TestCase):
    """FF-02."""

    def setUp(self):
        self.repo = Repo()
        self.addCleanup(self.repo.close)
        with (self.repo.dir / ".gitignore").open("a", encoding="utf8") as f:
            f.write("\nlocal/\ndeps/\n")
        self.repo.path("tests").mkdir()
        self.repo.path("tests/t.txt").write_text("x\n", encoding="utf-8")
        self.repo.commit("a test and ignore rules")
        self.sha = self.repo.head()
        self.branch = self.repo.git("symbolic-ref", "--short", "HEAD")

    def edits_while_running(self, value):
        """An editor writing to the working copy while the red run is going: an ignored, an untracked and a
        tracked file."""
        if value:
            (self.repo.dir / "local").mkdir(exist_ok=True)
            (self.repo.dir / "local/note.txt").write_text("draft", encoding="utf8")
            (self.repo.dir / "scratch.txt").write_text("scratch", encoding="utf8")
            (self.repo.dir / "README.md").write_text("edited\n", encoding="utf8")

    def assertEditsKept(self):
        self.assertEqual((self.repo.dir / "local/note.txt").read_text(encoding="utf8"), "draft")
        self.assertEqual((self.repo.dir / "scratch.txt").read_text(encoding="utf8"), "scratch")
        self.assertEqual((self.repo.dir / "README.md").read_text(encoding="utf8"), "edited\n")
        self.assertEqual(self.repo.git("symbolic-ref", "--short", "HEAD"), self.branch)
        self.assertNotIn("feature-flow-red-", self.repo.git("worktree", "list"))

    def test_files_written_during_a_red_run_survive_and_red_is_still_seen(self):
        with chdir(self.repo.dir):
            self.assertTrue(proof._red(self.sha, py("raise SystemExit(1)"), 1, self.edits_while_running))
        self.assertEditsKept()

    def test_files_written_during_a_green_run_survive(self):
        with chdir(self.repo.dir):
            self.assertFalse(proof._red(self.sha, py("pass"), 1, self.edits_while_running))
        self.assertEditsKept()

    def test_files_written_during_a_timed_out_run_survive(self):
        with chdir(self.repo.dir):
            self.assertFalse(proof._red(self.sha, py("import time; time.sleep(30)"), 0.02, self.edits_while_running))
        self.assertEditsKept()

    def test_historical_writes_and_deletes_are_private_even_on_failure_or_timeout(self):
        for root in ("local", "deps"):
            directory = self.repo.path(root)
            directory.mkdir()
            for name in ("report", "draft"):
                (directory / name).write_text("original", encoding="utf8")
        for suffix, red in (("pass", False), ("raise SystemExit(1)", True),
                            ("import time; time.sleep(30)", False)):
            cmd = py("from pathlib import Path; Path('local').mkdir(exist_ok=True); "
                     "Path('local/report').write_text('changed'); Path('local/draft').unlink(missing_ok=True); "
                     "Path('deps/report').write_text('changed'); Path('deps/draft').unlink(); " + suffix)
            with chdir(self.repo.dir):
                self.assertEqual(proof._red(self.sha, cmd, 0.03, lambda _: None), red)
            for root in ("local", "deps"):
                for name in ("report", "draft"):
                    self.assertEqual(self.repo.path(root + "/" + name).read_text(), "original")

    def test_the_test_command_runs_at_the_commit_and_sees_installed_dependencies(self):
        (self.repo.dir / "deps").mkdir()
        (self.repo.dir / "deps/lib.txt").write_text("installed", encoding="utf8")
        self.repo.path("tests/t.txt").write_text("changed later\n", encoding="utf-8")
        self.repo.commit("later")
        check = py("import sys; ok = open('deps/lib.txt').read() == 'installed' and "
                   "open('tests/t.txt').read() == 'x\\n'; sys.exit(1 if ok else 0)")
        with chdir(self.repo.dir):
            self.assertTrue(proof._red(self.sha, check, 1, lambda v: None))
        self.assertEqual((self.repo.dir / "deps/lib.txt").read_text(encoding="utf8"), "installed")


if __name__ == "__main__":
    unittest.main()
