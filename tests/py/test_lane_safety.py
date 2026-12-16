"""Transitions between serial and lane work, incomplete leases and interrupted merges."""

import unittest

from helpers import Repo
from test_lanes_drive import Drive, PYTHON, git


class LaneSafety(unittest.TestCase):
    def setUp(self):
        self.repo = Repo(tickets=())
        self.addCleanup(self.repo.close)

    def serial(self):
        d = Drive(self, self.repo, (("01-a", "A", "—", ["Level: 2", "Touches: work-01-a.txt"]),), lanes="1")
        self.assertTrue(d.call("next")[1].startswith("BUILD "))
        self.repo.resolve("plans/f/tasks/01-a.md")
        return d

    def test_takeover_cannot_skip_a_pending_build_or_review(self):
        d = self.serial()
        for phase in ("build", "review"):
            before = self.repo.state()
            self.assertEqual(before["phase"], phase)
            rc, out = self.repo.flow("start", FLOW_TAKEOVER="1", FLOW_LANES="2")
            self.assertEqual(rc, 1, out)
            self.assertIn("FLOW_LANES=1", out)
            self.assertEqual(self.repo.state(), before)
            if phase == "build":
                self.assertTrue(d.call("next")[1].startswith("REVIEW "))
        self.assertIn("GATE-PASS", self.repo.log())
        self.assertNotIn(",DONE\n", self.repo.log())

    def test_review_preserves_a_distinct_staged_version(self):
        d = self.serial()
        self.assertTrue(d.call("next")[1].startswith("REVIEW "))
        path = self.repo.path("work-01-a.txt")
        original = path.read_bytes()
        path.write_bytes(b"draft\n")
        self.repo.git("add", path.name)
        path.write_bytes(original)
        rc, out = d.call("next")
        self.assertEqual(rc, 1, out)
        self.assertIn("staged and unstaged", out)
        self.assertEqual(self.repo.git("show", ":" + path.name), "draft")
        self.assertEqual(path.read_bytes(), original)

    def failed_smoke(self):
        d = Drive(self, self.repo, (("01-a", "A", "—", ["Level: 2", "Touches: a/"]),))
        d.env["FLOW_SMOKE"] = PYTHON + ' -c "raise SystemExit(1)"'
        self.assertIn("smoke test failed", d.call("next")[1])
        del d.env["FLOW_SMOKE"]
        return d

    def test_retry_reuses_unchanged_branch_after_smoke_failure(self):
        d = self.failed_smoke()
        rc, line = d.call("next")
        self.assertEqual(rc, 0, line)
        self.assertTrue(line.startswith("BUILD "), line)
        self.assertEqual(self.repo.state()["L1.base"], self.repo.head())

    def test_reset_removes_incomplete_lease(self):
        self.failed_smoke()
        self.assertEqual(self.repo.flow("reset", FLOW_TAKEOVER="1")[0], 0)
        self.assertEqual(self.repo.git("branch", "--list", "ff/f/01"), "")

    def test_retry_and_reset_preserve_a_moved_incomplete_lease(self):
        d = self.failed_smoke()
        lane = d.lane_dir(1)
        git(lane, "commit", "--allow-empty", "-qm", "work after the failed smoke")
        tip = git(lane, "rev-parse", "HEAD")
        self.assertIn("incomplete lease", d.call("next")[1])
        self.assertEqual(self.repo.flow("reset", FLOW_TAKEOVER="1")[0], 0)
        self.assertEqual(self.repo.git("rev-parse", "ff/f/01"), tip)

    def test_merge_preserves_unsaved_files_and_rejects_a_late_commit(self):
        d = Drive(self, self.repo, (("01-a", "A", "—", ["Level: 2", "Touches: a/"]),
                                    ("02-b", "B", "—", ["Level: 2", "Touches: b/"])))
        d.fill()
        d.build("01", {"a/x": "a"})
        d.build("02", {"b/y": "b"})
        self.assertEqual(d.review("02"), "WAIT 1")
        lane = d.lane_dir(1)
        where = lane.parent / "integrate"
        spec = where / "plans/f/spec.md"
        spec.write_text("unsaved draft", encoding="utf-8")
        (where / "new.txt").write_text("staged work", encoding="utf-8")
        git(where, "add", "new.txt")
        d.reply.write_text("REVIEW: PASS\n", encoding="utf-8")
        self.assertEqual(d.call("verdict", str(d.reply), "1")[0], 0)
        head = self.repo.head()
        self.assertIn("not clean", d.call("next", "1")[1])
        self.assertEqual(spec.read_text(encoding="utf-8"), "unsaved draft")
        self.assertEqual(git(where, "show", ":new.txt"), "staged work")
        git(where, "commit", "-qam", "save both edits")
        approved = self.repo.state()["L1.branch_tip"]
        (lane / "late.txt").write_text("outside the review", encoding="utf-8")
        git(lane, "add", "late.txt")
        git(lane, "commit", "-qm", "late commit")
        rc, out = d.call("next")
        self.assertEqual(rc, 1, out)
        self.assertIn(approved, out)
        self.assertIn(git(lane, "rev-parse", "HEAD"), out)
        self.assertEqual(self.repo.head(), head)
        self.assertEqual(self.repo.state()["L1.branch_tip"], approved)
