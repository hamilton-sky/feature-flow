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
from test_drive import Fixture, brief, wakes

sys.path.insert(0, str(helpers.ROOT))
from skywrights.commands import drive, drive_session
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


class StartAndFromState(unittest.TestCase):
    def test_from_state_after_handoff_takes_a_new_session_and_finishes(self):
        fx = Fixture(self, tickets_per_session="1")
        first = fx.drive("--launcher", fx.fake(), "--start", remove=NO_SESSION, SKYWRIGHTS_UNATTENDED="1")
        self.assertEqual(first.returncode, 15, brief(first))
        folder = fx.repo.path(SESSION).parent
        saved = drive_session.read(folder, "f")
        self.assertIn("skywrights drive f --from-state", fx.read(".skywrights/state/handoff-f.md"))
        result = fx.read(".skywrights/state/result-f.json")
        self.assertNotIn(saved["trust"], result)
        self.assertNotIn(saved["session"], result)
        again = fx.drive("--launcher", fx.fake(), "--from-state", remove=NO_SESSION, SKYWRIGHTS_UNATTENDED="1")
        self.assertEqual(again.returncode, 0, brief(again))
        resumed = drive_session.read(folder, "f")
        self.assertNotIn("HANDOFF", resumed)
        self.assertNotEqual(saved["session"], resumed["session"])

    def test_start_takes_the_feature_and_keeps_a_private_session_file(self):
        fx = Fixture(self)
        done = fx.drive("--launcher", fx.fake(), "--start", remove=NO_SESSION)
        self.assertEqual(done.returncode, 0, brief(done))
        self.assertTrue(wakes(done)[0].startswith("WAKE done: "), brief(done))
        self.assertIn("STARTED f driver agent", done.stdout)
        self.assertIn("DRIVER-AGENT", fx.read(".skywrights/state/flow-f.log"))
        path = fx.repo.path(SESSION)
        if os.name != "nt":
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        values = drive_session.read(path.parent, "f")
        self.assertIn("SKYWRIGHTS_INTERNAL='{\"trust\": \"%s\", \"session\": \"%s\"}'" % (values["trust"], values["session"]),
                      fx.read(".skywrights/state/handoff-f.md"))

    def test_from_state_carries_on_after_a_fresh_checkout(self):
        fx = Fixture(self, {"builder_asks": {"02-b.md": "user"}, "po_last": "ANSWER: USER"})
        done = fx.drive("--launcher", fx.fake(), "--start", "--exit-codes", remove=NO_SESSION)
        self.assertEqual(done.returncode, 10, brief(done))
        fresh_machine(fx)
        check = doctor(fx)
        self.assertEqual(check.returncode, 0, check.stdout + check.stderr)
        self.assertNotIn("FIX", check.stdout)
        fx.scenario()
        path = fx.repo.path(T2)
        path.write_text(path.read_text(encoding="utf-8") + "\n## Consulted (user)\n\nYes, go ahead.\n", encoding="utf-8")
        git(fx.repo.dir, "commit", "-qam", "answer")
        again = fx.drive("--launcher", fx.fake(), "--from-state", "--exit-codes", remove=NO_SESSION)
        self.assertEqual(again.returncode, 0, brief(again))
        self.assertTrue(wakes(again)[0].startswith("WAKE done: "), brief(again))

    def test_doctor_portable_names_a_shallow_clone_and_a_missing_session(self):
        fx = Fixture(self, {"builder_asks": {"02-b.md": "user"}, "po_last": "ANSWER: USER"})
        fx.drive("--launcher", fx.fake(), "--start", remove=NO_SESSION)
        fresh_machine(fx, depth=1)
        fx.repo.path(SESSION).unlink()
        check = doctor(fx)
        self.assertEqual(check.returncode, 1, check.stdout + check.stderr)
        self.assertIn("shallow clone", check.stdout)
        self.assertIn("no session file", check.stdout)

    def test_from_state_refuses_a_session_file_others_can_read(self):
        if os.name == "nt":
            self.skipTest("POSIX file modes")
        fx = Fixture(self)
        fx.start()
        drive_session.write(fx.repo.path(".skywrights/state"), "f", fx.digest, fx.token)
        os.chmod(str(fx.repo.path(SESSION)), 0o644)
        done = fx.drive("--launcher", fx.fake(), "--from-state", remove=NO_SESSION)
        self.assertEqual(done.returncode, 2, brief(done))
        self.assertIn("chmod 600", done.stderr)
        self.assertEqual(wakes(done), [])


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
