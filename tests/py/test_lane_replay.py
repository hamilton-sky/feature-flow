"""The replay isolates plan decisions from host overrides. No model calls or wall time estimates."""
import os
import sys
import unittest
from unittest.mock import patch

import helpers
from helpers import ROOT, Repo
from test_lanes_drive import Drive

sys.path.insert(0, str(ROOT))
from benchmarks.lane_replay import TASKS, replay


class Replay(unittest.TestCase):
    def test_four_schedules_keep_the_original_source_collision(self):
        with patch.dict(os.environ, helpers.pack(lanes="1", fast="1")):
            rows = replay()
        self.assertEqual([r["starts"] for r in rows], [["01"], ["01"], ["01", "02"], ["01", "02"]])
        self.assertIn("Story", rows[1]["reason"])
        self.assertIn("Lanes: 1", rows[0]["reason"])
        for row in rows:
            if row["story"]:
                self.assertEqual((row["ready"], row["compatible"]), (2, 2))
                self.assertFalse(row["waits"])
                continue
            self.assertEqual((row["ready"], row["compatible"]), (3, 2))
            self.assertIn("03 waits for 02: level 3 shares the folder skywrights/", row["waits"])

    def test_real_first_assignments_match_each_replay(self):
        for row in replay():
            with self.subTest(lanes=row["lanes"], story=row["story"]):
                repo = Repo(tickets=())
                self.addCleanup(repo.close)
                tasks = []
                for i, (path, deps) in enumerate(TASKS, 1):
                    header = ["Level: 3", "Touches: %s, tests/test_%d.py" % (path, i)]
                    if row["story"] and 2 <= i <= 4:
                        header.append("Story: ui")
                    tasks.append(("%02d-work" % i, "Ticket %02d" % i, deps or "—", header))
                extra = "Mode: feature\nLanes: %s\n" % row["lanes"]
                drive = Drive(self, repo, tasks, lanes="", extra=extra + ("Story ui: strict\n" if row["story"] else ""))
                if repo.state().get("lanes"):
                    self.assertTrue(drive.fill().startswith("WAIT "), drive.lines)
                    actual = [p[3] for p in drive.pending]
                else:
                    rc, first = drive.call("next")
                    self.assertEqual(rc, 0, first)
                    self.assertTrue(first.startswith("BUILD "), first)
                    actual = [first.split()[2]]
                self.assertEqual(actual, row["starts"])
