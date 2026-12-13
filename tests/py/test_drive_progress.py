"""Ticket 03 of thin-orchestrator: drive prints a PROGRESS line every FLOW_PROGRESS seconds and logs it, with the WAKE
line last in both."""

import unittest

import helpers  # noqa: F401  (puts the checkout on the path)
from test_drive import FAKE, Fixture, brief, wakes

LOG = ".feature-flow/state/progress-f.log"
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
        fx, done = sleepy(self, FLOW_PROGRESS="1")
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
        fx, done = sleepy(self, FLOW_PROGRESS="0")
        first = fx.read(LOG)
        self.assertIn(" WAKE done: ", first)
        again = fx.drive("--launcher", fx.fake(), FLOW_PROGRESS="0")
        self.assertEqual(again.returncode, 0, brief(again))
        self.assertTrue(fx.read(LOG).startswith(first))
        self.assertGreater(len(fx.read(LOG)), len(first))

    def test_flow_progress_zero_prints_no_progress_line(self):
        fx, done = sleepy(self, FLOW_PROGRESS="0")
        self.assertEqual(done.returncode, 0, brief(done))
        self.assertEqual(progress(done.stdout), [])
        self.assertNotIn(" PROGRESS ", fx.read(LOG))

    def test_a_bad_flow_progress_exits_2_naming_it(self):
        fx = Fixture(self)
        fx.start()
        done = fx.drive("--launcher", fx.fake(), FLOW_PROGRESS="abc")
        self.assertEqual(done.returncode, 2, brief(done))
        self.assertIn("abc", done.stderr)
        self.assertEqual(wakes(done), [])


class Interval(unittest.TestCase):
    def test_the_interval_comes_from_flow_progress(self):
        from feature_flow.commands import drive

        self.assertEqual(drive.progress_interval({}), 180)
        self.assertEqual(drive.progress_interval({"FLOW_PROGRESS": "0"}), 0)
        self.assertEqual(drive.progress_interval({"FLOW_PROGRESS": "45"}), 45)
        for bad in ("abc", "1.5", "-3"):
            with self.assertRaises(ValueError) as caught:
                drive.progress_interval({"FLOW_PROGRESS": bad})
            self.assertIn(bad, str(caught.exception))


if __name__ == "__main__":
    unittest.main()
