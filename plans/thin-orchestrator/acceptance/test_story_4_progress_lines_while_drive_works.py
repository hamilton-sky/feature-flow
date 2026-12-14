"""Story 4: a PROGRESS line every FLOW_PROGRESS seconds on stdout and in the progress log."""

import importlib
import re
import unittest

from fixture import Fixture, PROGRESS_LOG, brief, wake_lines

PROGRESS = re.compile(r"^PROGRESS f ticket (\d\d|-) (build|review|ask|test|decide|scouts|next) \d+ min$")


def progress_lines(text):
    return [line for line in text.splitlines() if line.startswith("PROGRESS ")]


class Progress(unittest.TestCase):
    # - [ ] With `FLOW_PROGRESS=1` and a fake builder that takes about 3 seconds, `drive` prints at least two
    #   `PROGRESS` lines that name the ticket, the step and the minutes in it, and the same lines are in
    #   `.feature-flow/state/progress-<feature>.log`.
    def test_progress_lines_name_the_ticket_the_step_and_the_minutes_and_are_logged(self):
        fx = Fixture(self, {"builder_sleep": 3})
        fx.start()
        done = fx.drive("--launcher", fx.fake(), FLOW_PROGRESS="1")
        self.assertEqual(done.returncode, 0, brief(done))
        printed = progress_lines(done.stdout)
        self.assertGreaterEqual(len(printed), 2, brief(done))
        for line in printed:
            self.assertRegex(line, PROGRESS)
        self.assertTrue(any(" ticket 01 build " in line for line in printed), printed)
        log = fx.read(PROGRESS_LOG).splitlines()
        logged = [line.split(" ", 1)[1] for line in log if " PROGRESS " in line]
        for line in printed:
            self.assertIn(line, logged)
        for line in log:  # each line starts with a UTC ISO time
            self.assertRegex(line, r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d")
        self.assertEqual(len(wake_lines(done.stdout)), 1, brief(done))

    # - [ ] With `FLOW_PROGRESS=0`, `drive` prints no `PROGRESS` line.
    def test_flow_progress_zero_prints_no_progress_line(self):
        fx = Fixture(self, {"builder_sleep": 3})
        fx.start()
        done = fx.drive("--launcher", fx.fake(), FLOW_PROGRESS="0")
        self.assertEqual(done.returncode, 0, brief(done))
        self.assertTrue(wake_lines(done.stdout), brief(done))
        self.assertEqual(progress_lines(done.stdout), [])

    # - [ ] `feature_flow.commands.drive.progress_interval(environ)` returns `180` for an environment without
    #   `FLOW_PROGRESS`, `0` for `FLOW_PROGRESS=0`, and raises `ValueError` naming the value for
    #   `FLOW_PROGRESS=abc`.
    def test_progress_interval_defaults_to_180_zero_for_off_and_rejects_text(self):
        try:
            drive = importlib.import_module("feature_flow.commands.drive")
        except ImportError as problem:
            self.fail("feature_flow.commands.drive is missing: %s" % problem)
        self.assertEqual(drive.progress_interval({}), 180)
        self.assertEqual(drive.progress_interval({"FLOW_PROGRESS": "0"}), 0)
        self.assertEqual(drive.progress_interval({"FLOW_PROGRESS": "45"}), 45)
        with self.assertRaises(ValueError) as caught:
            drive.progress_interval({"FLOW_PROGRESS": "abc"})
        self.assertIn("abc", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
