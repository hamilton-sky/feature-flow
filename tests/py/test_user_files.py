"""A run never deletes work it does not own: reset drops only clean lane worktrees and the plan's own ticket branches
(ff/<feature>/<NN>), and refuses before changing anything when a lane holds uncommitted work."""

import sys
import unittest

from helpers import ROOT, Repo

sys.path.insert(0, str(ROOT))

from skywrights.conductor import lanes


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


if __name__ == "__main__":
    unittest.main()
