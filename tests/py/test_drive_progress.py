"""Ticket 03 of thin-orchestrator: drive prints a PROGRESS line every FLOW_PROGRESS seconds and logs it, with the WAKE
line last in both."""

import unittest

import helpers
from test_drive import FAKE, Fixture, brief, wakes

LOG = ".skywrights/state/progress-f.log"
assert helpers.ROOT.is_dir()
SLEEPY = FAKE.replace("bump(agent)\n", 'bump(agent)\nif agent == "ticket-builder":\n'
                      '    import time\n    time.sleep(scenario.get("builder_sleep", 0))\n', 1)


def sleepy(test, **env):
    fx = Fixture(test, {"builder_sleep": 3})
    fx.script.write_text(SLEEPY, encoding="utf-8")
    fx.start()
    return fx, fx.drive("--launcher", fx.fake(), **env)


def progress(text):
    return [line for line in text.splitlines() if line.startswith("PROGRESS ")]


class ProgressLines(unittest.TestCase):
    def test_a_slow_builder_gives_progress_lines_on_stdout_and_in_the_log_with_the_wake_last(self):
        fx, done = sleepy(self, progress="1")
        self.assertEqual(done.returncode, 0, brief(done))
        printed = progress(done.stdout)
        self.assertGreaterEqual(len([l for l in printed if " ticket 01 build " in l]), 2, brief(done))
        log = fx.read(LOG).splitlines()
        logged = [line.split(" ", 1)[1] for line in log if " PROGRESS " in line]
        self.assertEqual(printed, logged)
        found = wakes(done)
        self.assertEqual(len(found), 1, brief(done))
        self.assertEqual(done.stdout.rstrip("\n").splitlines()[-1], found[0])
        self.assertEqual(log[-1].split(" ", 1)[1], found[0])
        self.assertRegex(log[-1], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ WAKE done: ")

    def test_the_log_is_appended_across_runs(self):
        fx, done = sleepy(self, progress="0")
        first = fx.read(LOG)
        self.assertIn(" WAKE done: ", first)
        again = fx.drive("--launcher", fx.fake(), progress="0")
        self.assertEqual(again.returncode, 0, brief(again))
        self.assertTrue(fx.read(LOG).startswith(first))
        self.assertGreater(len(fx.read(LOG)), len(first))

    def test_flow_progress_zero_prints_no_progress_line(self):
        fx, done = sleepy(self, progress="0")
        self.assertEqual(done.returncode, 0, brief(done))
        self.assertEqual(progress(done.stdout), [])
        self.assertNotIn(" PROGRESS ", fx.read(LOG))

    def test_a_bad_flow_progress_exits_2_naming_it(self):
        fx = Fixture(self)
        fx.start()
        done = fx.drive("--launcher", fx.fake(), progress="abc")
        self.assertEqual(done.returncode, 2, brief(done))
        self.assertIn("abc", done.stderr)
        self.assertEqual(wakes(done), [])


class ShortSteps(unittest.TestCase):
    def test_short_steps_do_not_push_the_next_line_back(self):
        """A run of steps each shorter than the interval still prints a line once the interval has passed."""
        import io
        import types
        from contextlib import redirect_stdout
        from unittest import mock

        from skywrights.commands import drive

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
        from skywrights.commands import drive

        self.assertEqual(drive.progress_interval(helpers.pack({})), 180)
        self.assertEqual(drive.progress_interval(helpers.pack({"progress": "0"})), 0)
        self.assertEqual(drive.progress_interval(helpers.pack({"progress": "45"})), 45)
        for bad in ("abc", "1.5", "-3"):
            with self.assertRaises(ValueError) as caught:
                drive.progress_interval(helpers.pack({"progress": bad}))
            self.assertIn(bad, str(caught.exception))


if __name__ == "__main__":
    unittest.main()
