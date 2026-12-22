"""drive prints a PROGRESS line every `progress` seconds and logs it, with the WAKE
line last in both."""

import io
import tempfile
import types
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import helpers

assert helpers.ROOT.is_dir()


def progress(text):
    return [line for line in text.splitlines() if line.startswith("PROGRESS ")]


class ProgressLog(unittest.TestCase):
    """The progress writer itself. The run that prints PROGRESS lines to stdout and the log with the WAKE last is
    test_drive.Runs.test_done_gives_one_wake_and_resolves_both_tickets."""

    def writer(self, **fields):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        log = Path(folder.name) / "progress-f.log"
        return types.SimpleNamespace(feature="f", ticket="01", step="build", since=0.0, progress_log=log, **fields), log

    def test_the_log_is_appended_across_runs(self):
        from skywrights.commands import run_loop as drive

        first, log = self.writer()
        drive.Driver.log(first, "WAKE done: f is complete")
        before = log.read_text(encoding="utf-8")
        self.assertRegex(before, r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ WAKE done: ")
        again, _ = self.writer()
        again.progress_log = log  # a second run of the same feature
        drive.Driver.log(again, "WAKE done: f is complete")
        after = log.read_text(encoding="utf-8")
        self.assertTrue(after.startswith(before))
        self.assertGreater(len(after), len(before))

    def test_flow_progress_zero_prints_no_progress_line(self):
        from skywrights.commands import run_loop as drive

        fake, log = self.writer(interval=drive.progress_interval(helpers.pack({"progress": "0"})), due=0.0, logged=[])
        fake.log = fake.logged.append
        with mock.patch.object(drive.time, "monotonic", lambda: 10000.0), redirect_stdout(io.StringIO()) as out:
            drive.Driver.tick(fake)
        self.assertEqual(progress(out.getvalue()), [])
        self.assertEqual(fake.logged, [])
        self.assertFalse(log.exists())


class ShortSteps(unittest.TestCase):
    def test_short_steps_do_not_push_the_next_line_back(self):
        """A run of steps each shorter than the interval still prints a line once the interval has passed."""
        from skywrights.commands import run_loop as drive

        clock = [100.0]
        fake = types.SimpleNamespace(feature="f", ticket="-", step="next", since=100.0, interval=180, due=280.0,
                                     logged=[])
        fake.log = fake.logged.append
        with mock.patch.object(drive.time, "monotonic", lambda: clock[0]), redirect_stdout(io.StringIO()) as out:
            for step in range(4):
                clock[0] += 60
                drive.Driver.mark(fake, "build", "0%d" % (step + 1))
                drive.Driver.tick(fake)
        self.assertEqual(len(progress(out.getvalue())), 1, out.getvalue())
        self.assertEqual(fake.logged, progress(out.getvalue()))


class Interval(unittest.TestCase):
    def test_the_interval_comes_from_flow_progress(self):
        from skywrights.commands import run_loop as drive

        self.assertEqual(drive.progress_interval(helpers.pack({})), 180)
        self.assertEqual(drive.progress_interval(helpers.pack({"progress": "0"})), 0)
        self.assertEqual(drive.progress_interval(helpers.pack({"progress": "45"})), 45)
        for bad in ("abc", "1.5", "-3"):
            with self.assertRaises(ValueError) as caught:
                drive.progress_interval(helpers.pack({"progress": bad}))
            self.assertIn(bad, str(caught.exception))


if __name__ == "__main__":
    unittest.main()
