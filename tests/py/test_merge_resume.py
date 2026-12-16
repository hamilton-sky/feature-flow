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
        values[self.lane + ".merge_from"] = self.head_before
        values[self.lane + ".branch_tip"] = self.tip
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

    def test_divergence_preserves_both_tips_across_retries(self):
        git(self.repo.dir, "reset", "-q", "--hard", self.head_before)
        self.repo.path("diverged").write_text("unrelated", encoding="utf8")
        self.repo.commit("another head")
        moved = self.repo.head()
        self.crashed(self.merged)
        for _ in range(2):
            rc, out = self.drive.call("next")
            self.assertEqual(rc, 1, out)
            self.assertIn("diverged", out)
            self.assertEqual(self.read_state()[self.lane + ".merge_to"], self.merged)
            self.assertEqual(self.read_state()[self.lane + ".merge_from"], self.head_before)
            self.assertEqual(self.repo.head(), moved)
        git(self.repo.dir, "reset", "-q", "--hard", self.head_before)
        self.assertFinishedOnce()

    def test_finish_preflights_idle_lane_and_integration_before_deletion(self):
        item = self.drive.find("REVIEW", "01")
        self.drive.reply.write_text("REVIEW: PASS\n", encoding="utf8")
        self.assertEqual(self.drive.call("verdict", str(self.drive.reply), item[1])[0], 0)
        draft = self.lane_dir() / "draft.txt"
        draft.write_text("private draft", encoding="utf8")
        rc, out = self.drive.call("next", item[1])
        self.assertEqual(rc, 1, out)
        self.assertIn("draft.txt", out)
        self.assertEqual(draft.read_text(), "private draft")
        merged = self.repo.head()
        integration = self.lane_dir().parent / "integrate"
        self.assertTrue(integration.is_dir())
        draft.unlink()
        ignored = integration / "personal.local"
        with self.repo.path(".git/info/exclude").open("a") as handle:
            handle.write("\npersonal.local\n")
        ignored.write_text("mine", encoding="utf8")
        rc, out = self.drive.call("next")
        self.assertEqual(rc, 1, out)
        self.assertIn("personal.local", out)
        self.assertEqual(ignored.read_text(), "mine")
        self.assertTrue(self.lane_dir().exists())
        ignored.unlink()
        self.assertTrue(self.drive.fill().startswith("DONE"))
        self.assertEqual(self.repo.head(), merged)
        self.assertEqual(self.read_state()["done"], "2")
        self.assertFalse(integration.exists())

    def test_the_expected_previous_tip_can_retry(self):
        git(self.repo.dir, "reset", "-q", "--hard", self.head_before)
        git(self.repo.dir, "branch", "ff/f/02", self.tip)
        git(self.lane_dir(), "checkout", "-q", "ff/f/02")
        self.crashed(self.merged)
        self.assertFinishedOnce()


if __name__ == "__main__":
    unittest.main()
