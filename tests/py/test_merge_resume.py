"""A lane merge stopped part way (the process killed after git moved the feature branch, or after it deleted the
ticket branch, but before the run state was saved) is finished by the next `next`: the ticket counts as done once,
the lane is freed, and calling again changes nothing. A merge whose fast-forward never happened is merged again."""

import unittest

from helpers import Repo
from test_lanes_drive import Drive, git

STATE = ".feature-flow/state/flow-f.state"


class MergeResume(unittest.TestCase):
    def setUp(self):
        self.repo = Repo(tickets=())
        self.addCleanup(self.repo.close)
        self.drive = Drive(self, self.repo, (
            ("01-a", "A", "—", ["Level: 2", "Touches: a/"]),
            ("02-b", "B", "—", ["Level: 2", "Touches: b/"]),
        ))
        self.assertEqual(self.drive.fill(), "WAIT 1,2")
        self.drive.build("01", {"a/x.txt": "x\n"})
        self.drive.build("02", {"b/y.txt": "y\n"})
        self.before = self.read_state()
        self.head_before = self.repo.head()
        self.tip = git(self.repo.dir, "rev-parse", "ff/f/02")
        self.lane = [k for k, v in self.before.items() if k.endswith(".num") and v == "02"][0].split(".")[0]
        self.assertEqual(self.drive.review("02"), "WAIT 1")  # 02 merges for real
        self.after = self.read_state()
        self.merged = self.repo.head()

    def read_state(self):
        return dict(self.repo.state())

    def write_state(self, values):
        self.repo.path(STATE).write_text("".join("%s=%s\n" % kv for kv in values.items()), encoding="utf-8")

    def crashed(self, merge_to):
        """The state as it was saved just before git moved the feature branch: lane 02 waits in its merge with the
        merge it meant to make, and the ticket is not counted yet."""
        values = dict(self.after)
        for key, value in self.before.items():
            if key.startswith(self.lane + "."):
                values[key] = value
        values[self.lane + ".phase"] = "merge"
        values[self.lane + ".merge_to"] = merge_to
        values["done"] = str(int(self.after.get("done", "0")) - 1)
        values["session_done"] = str(int(self.after.get("session_done", "0")) - 1)
        self.write_state(values)

    def lane_dir(self):
        return self.drive.lane_dir(self.lane[1:])

    def assertFinishedOnce(self):
        for _ in range(2):  # resume twice: the second call has nothing left to finish
            rc, out = self.drive.call("next")
            self.assertEqual(rc, 0, out)
            self.assertTrue(out.startswith("WAIT 1"), out)
            state = self.read_state()
            self.assertEqual(state.get("done"), self.after.get("done"))
            self.assertFalse([k for k in state if k.startswith(self.lane + ".")], state)
        self.assertEqual(self.repo.head(), self.merged)
        self.assertEqual(git(self.repo.dir, "branch", "--list", "ff/f/02"), "")
        self.assertEqual(self.repo.log().count("MERGED-%s-RESUMED" % self.lane[1:]), 1)

    def test_a_stop_after_the_branch_was_deleted_finishes_the_merge(self):
        self.crashed(self.merged)
        self.assertFinishedOnce()

    def test_a_stop_before_the_branch_was_deleted_deletes_it_and_finishes(self):
        git(self.repo.dir, "branch", "ff/f/02", self.tip)
        git(self.lane_dir(), "checkout", "-q", "ff/f/02")
        self.crashed(self.merged)
        self.assertFinishedOnce()

    def test_a_stop_before_the_fast_forward_merges_again(self):
        git(self.repo.dir, "reset", "-q", "--hard", self.head_before)
        git(self.repo.dir, "branch", "ff/f/02", self.tip)
        git(self.lane_dir(), "checkout", "-q", "ff/f/02")
        self.crashed("0" * 40)  # a merge that never landed
        rc, out = self.drive.call("next")
        self.assertEqual(rc, 0, out)
        self.assertTrue(out.startswith("WAIT 1"), out)
        state = self.read_state()
        self.assertEqual(state.get("done"), self.after.get("done"))
        self.assertTrue(self.repo.path("b/y.txt").is_file())
        self.assertEqual(git(self.repo.dir, "branch", "--list", "ff/f/02"), "")
        self.assertNotIn("RESUMED", self.repo.log())

    def test_a_diverged_head_does_not_count_the_old_merge(self):
        git(self.repo.dir, "reset", "-q", "--hard", self.head_before)
        git(self.repo.dir, "branch", "ff/f/02", self.tip)
        git(self.lane_dir(), "checkout", "-q", "ff/f/02")
        self.crashed(self.merged)  # recorded, but the feature branch no longer holds it
        rc, out = self.drive.call("next")
        self.assertEqual(rc, 0, out)
        self.assertNotIn("RESUMED", self.repo.log())
        self.assertTrue(self.repo.path("b/y.txt").is_file())
        self.assertEqual(self.read_state().get("done"), self.after.get("done"))


if __name__ == "__main__":
    unittest.main()
