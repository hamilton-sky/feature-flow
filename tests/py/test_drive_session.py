"""Running drive with no session around it, on a machine that may be fresh: `drive --start`, the session file and
`drive --from-state`, SKYWRIGHTS_DRIVE_MINUTES, `doctor --portable`, and flow-code fingerprints that do not depend on
where skywrights is installed."""

import glob
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

import helpers

sys.path.insert(0, str(helpers.ROOT))
from skywrights.commands import run_loop as drive, drive_session
from skywrights.conductor import codehash

SESSION = ".skywrights/state/session-f"
T2 = "plans/f/tasks/02-b.md"
NO_SESSION = ("trust", "session")


def git(top, *args):
    subprocess.run(["git"] + list(args), cwd=str(top), check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def doctor(fx):
    return subprocess.run([sys.executable, "-m", "skywrights", "doctor", "f", "--portable"], cwd=str(fx.repo.dir),
                          env=helpers.pack(fx.env()), stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
                          timeout=120)


def wipe(path):
    """rmtree that also removes Git's read-only object files, which Windows refuses to delete."""
    def writable(func, name, _info):
        os.chmod(name, stat.S_IWRITE)
        func(name)
    shutil.rmtree(path, onerror=writable)


def fresh_machine(fx, depth=None):
    """Push the branch to a bare origin, keep .skywrights/state/, then wipe the checkout and the runner's temp
    receipts, clone the branch again to the same path and restore the state folder."""
    top = fx.repo.dir
    outer = Path(tempfile.mkdtemp())
    fx.test.addCleanup(wipe, str(outer))
    bare = outer / "origin.git"
    git(outer, "clone", "-q", "--bare", str(top), str(bare))
    saved = outer / "state"
    shutil.copytree(str(top / ".skywrights" / "state"), str(saved), symlinks=True)
    for receipts in glob.glob(os.path.join(tempfile.gettempdir(), "skywrights-receipts-*")):
        shutil.rmtree(receipts, ignore_errors=True)
    wipe(str(top))
    git(outer, "clone", "-q", *(["--depth", str(depth)] if depth else []), bare.as_uri(), str(top))
    git(top, "config", "user.email", "t@t")
    git(top, "config", "user.name", "t")
    shutil.copytree(str(saved), str(top / ".skywrights" / "state"), symlinks=True)


class Minutes(unittest.TestCase):
    def driver(self, top, **environ):
        environ = helpers.pack(dict({"trust": "a.b", "session": "s"}, **environ))
        return drive.Driver("f", top, None, None, environ)

    def test_parsing(self):
        self.assertIsNone(drive_session.minutes({}))
        self.assertIsNone(drive_session.minutes({"SKYWRIGHTS_DRIVE_MINUTES": "0"}))
        self.assertEqual(drive_session.minutes({"SKYWRIGHTS_DRIVE_MINUTES": "50"}), 3000)
        for bad in ("-1", "1.5", "abc"):
            with self.assertRaises(ValueError):
                drive_session.minutes({"SKYWRIGHTS_DRIVE_MINUTES": bad})

    def test_out_of_time_wakes_time_between_steps(self):
        with tempfile.TemporaryDirectory() as outer:
            driver = self.driver(Path(outer).resolve(), SKYWRIGHTS_DRIVE_MINUTES="5")
            driver.out_of_time()  # time is left: nothing happens
            driver.deadline = time.monotonic() - 1
            with self.assertRaises(drive.Wake) as caught:
                driver.out_of_time()
            self.assertEqual(caught.exception.reason, "time")
            self.assertIn("SKYWRIGHTS_DRIVE_MINUTES=5", caught.exception.text)

    def test_an_agent_still_running_at_the_limit_is_stopped_with_wake_time(self):
        class Hung:
            name = "hung"

            def command(self, agent, prompt, top, reply):
                return [sys.executable, "-c", "import time; time.sleep(60)"]

            def reply(self, done, reply):
                return done.stdout

        with tempfile.TemporaryDirectory() as outer:
            driver = drive.Driver("f", Path(outer).resolve(), None, Hung(), helpers.pack({"trust": "a.b", "session": "s"}))
            driver.deadline, driver.limit_minutes = time.monotonic() + 1, 1
            with self.assertRaises(drive.Wake) as caught:
                driver.start_all([("ticket-builder", "x")])
            self.assertEqual(caught.exception.reason, "time")


class Fingerprint(unittest.TestCase):
    def test_a_file_outside_the_repo_is_named_by_where_it_is_installed(self):
        top = Path("/work/repo")
        places = [("<package>", Path("/opt/py3.12/site-packages")), ("<install>", Path("/opt/py3.12/site-packages/ff"))]
        self.assertEqual(codehash._name(Path("/work/repo/scripts/flow.py"), top, places), "scripts/flow.py")
        self.assertEqual(codehash._name(Path("/opt/py3.12/site-packages/skywrights/x.py"), top, places),
                         "<package>/skywrights/x.py")
        self.assertEqual(codehash._name(Path("/opt/py3.12/site-packages/ff/agents/a.md"), top, places),
                         "<install>/agents/a.md")
        self.assertEqual(codehash._name(Path("/elsewhere/b.md"), top, places), "/elsewhere/b.md")


if __name__ == "__main__":
    unittest.main()
