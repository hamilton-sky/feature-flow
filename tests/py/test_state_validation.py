"""A damaged state file is refused before any command can schedule or claim work.

Unknown phases (run or lane), a key written twice and a record cut off mid-write stop the conductor with the
file and the tickets left exactly as they were; `reset` recovers the run and keeps a copy of the damaged bytes.
"""

import unittest

from helpers import Repo

STATE = ".feature-flow/state/flow-f.state"


class DamagedState(unittest.TestCase):
    def setUp(self):
        self.repo = Repo()
        self.addCleanup(self.repo.close)
        rc, line = self.repo.flow("next")
        self.assertEqual(rc, 0, line)
        self.assertTrue(line.startswith("BUILD plans/f/tasks/01-a.md 01"), line)
        self.path = self.repo.path(STATE)
        self.good = self.path.read_bytes()

    def refused(self, data, why, command=("next",)):
        self.path.write_bytes(data)
        ticket = self.repo.path("plans/f/tasks/01-a.md").read_bytes()
        log, head = self.repo.log(), self.repo.head()
        rc, out = self.repo.flow(*command)
        self.assertEqual(rc, 1, out)
        self.assertIn("is damaged: %s" % why, out)
        self.assertEqual(self.path.read_bytes(), data)  # no claim, no counter, nothing rewritten
        self.assertEqual(self.repo.path("plans/f/tasks/01-a.md").read_bytes(), ticket)
        added = self.repo.log()[len(log):]  # only the stop itself is logged: no claim, no build, no verdict
        self.assertTrue(self.repo.log().startswith(log))
        self.assertEqual([row.split(",", 2)[2].split(" ", 1)[0] for row in added.splitlines()], ["STOP"])
        self.assertEqual(self.repo.head(), head)

    def test_an_unknown_phase_cannot_schedule(self):
        self.refused(self.good.replace(b"\nphase=build\n", b"\nphase=deploy\n"), "unknown phase 'deploy'")

    def test_an_unknown_lane_phase_cannot_schedule(self):
        self.refused(self.good + b"L1.phase=shipping\n", "unknown phase 'shipping' in lane 1")

    def test_a_duplicate_key_cannot_schedule(self):
        self.refused(self.good + b"phase=review\n", "phase appears twice")

    def test_a_truncated_record_cannot_schedule_or_resume(self):
        cut = self.good[:-7]
        self.refused(cut, "its last line is cut off")
        self.refused(cut, "its last line is cut off", ("resume", "--dry-run"))

    def test_reset_recovers_and_keeps_the_damaged_bytes(self):
        bad = self.good.replace(b"\nphase=build\n", b"\nphase=deploy\n")
        self.path.write_bytes(bad)
        rc, out = self.repo.flow("reset")
        self.assertEqual(rc, 0, out)
        copies = list(self.path.parent.glob("flow-f.state.damaged-*"))
        self.assertEqual(len(copies), 1, copies)
        self.assertEqual(copies[0].read_bytes(), bad)
        rc, line = self.repo.flow("next")
        self.assertEqual(rc, 0, line)
        self.assertTrue(line.startswith("BUILD plans/f/tasks/01-a.md 01"), line)

    def test_a_valid_state_still_schedules(self):
        rc, line = self.repo.flow("next")  # the builder has not finished: the same build is handed out again
        self.assertEqual(rc, 0, line)
        self.assertNotIn("damaged", line)


if __name__ == "__main__":
    unittest.main()
