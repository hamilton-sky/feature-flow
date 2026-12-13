"""Story 2: each hand-back is one WAKE line and a fresh handoff file the orchestrator can restart from."""

import datetime
import os
import re
import stat
import subprocess
import sys
import unittest

from fixture import Fixture, HANDOFF, ROOT, TRUST_RE, brief, utc_now, wake_lines

FOLLOWUP = "Rename the cache module once the old store is gone."


def section(text, heading):
    """The body of one `## <heading>` section of the handoff file."""
    match = re.search(r"^## %s\n(.*?)(?=^## |\Z)" % re.escape(heading), text, re.S | re.M)
    return match.group(1).strip() if match else None


class Wakes(unittest.TestCase):
    def setUp(self):
        self.before = utc_now()

    def start(self, scenario=None, **env):
        fx = Fixture(self, scenario, env=env)
        fx.repo.path("plans/f/followups.md").write_text("# Follow-ups\n\n- %s\n" % FOLLOWUP, encoding="utf-8")
        fx.repo.commit("followups")
        fx.start()
        return fx

    def one_wake(self, done, reason):
        self.assertEqual(done.returncode, 0, brief(done))
        wakes = wake_lines(done.stdout)
        self.assertEqual(len(wakes), 1, brief(done))
        self.assertTrue(wakes[0].startswith("WAKE %s: " % reason), wakes)
        return wakes[0]

    # - [ ] A question for the user (the fake builder asks `user`, and the product owner it is routed to first
    #   answers `ANSWER: USER`) ends `drive` with exactly one `WAKE ask-user: ...` line. The handoff file
    #   `.feature-flow/state/handoff-<feature>.md` exists and names that wake.
    def test_a_question_for_the_user_ends_drive_with_one_ask_user_wake_and_a_handoff_file(self):
        fx = self.start({"builder_asks": {"01-a.md": "user"}, "po_last": "ANSWER: USER"})
        done = fx.drive("--launcher", fx.fake())
        wake = self.one_wake(done, "ask-user")
        self.assertTrue(fx.repo.path(HANDOFF).is_file(), brief(done))
        self.assertIn(wake, fx.read(HANDOFF))

    # - [ ] A conductor STOP (for example a ticket still unresolved after its attempts) ends `drive` with
    #   exactly one `WAKE stop: ...` line that carries the STOP's reason, and a fresh handoff file.
    def test_a_conductor_stop_ends_drive_with_one_stop_wake_carrying_the_reason_and_a_handoff_file(self):
        fx = self.start({"builder_noop": True}, FLOW_MAX_RETRIES="1")
        done = fx.drive("--launcher", fx.fake())
        wake = self.one_wake(done, "stop")
        self.assertIn("01-a is still unresolved", wake)
        text = fx.read(HANDOFF)
        self.assertIn(wake, text)
        self.assertIn("STOP 01-a is still unresolved", text)  # the conductor's line, verbatim

    # - [ ] DONE ends `drive` with exactly one `WAKE done: ...` line and a fresh handoff file.
    def test_done_ends_drive_with_one_done_wake_and_a_fresh_handoff_file(self):
        fx = self.start()
        done = fx.drive("--launcher", fx.fake())
        wake = self.one_wake(done, "done")
        self.assertIn(wake, fx.read(HANDOFF))
        self.assertIn("DONE f is complete", fx.read(HANDOFF))

    # - [ ] Each handoff file is rewritten at the wake: its `Updated:` time is the wake's, and it holds the
    #   last `WAKE` line, the command to resume (with the latest `TRUST` digest), the ticket table and the
    #   plan's open follow-ups.
    def test_the_handoff_file_holds_the_updated_time_the_wake_the_resume_command_the_table_and_followups(self):
        fx = self.start()
        stale = fx.repo.path(HANDOFF)
        stale.parent.mkdir(parents=True, exist_ok=True)
        stale.write_text("# Handoff: f\n\nUpdated: 2020-01-01T00:00:00Z\n\nstale\n", encoding="utf-8")
        done = fx.drive("--launcher", fx.fake())
        wake = self.one_wake(done, "done")
        text = fx.read(HANDOFF)
        self.assertNotIn("stale", text)
        self.assertTrue(text.startswith("# Handoff: f\n"), text[:80])
        match = re.search(r"^Updated: (\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)", text, re.M)
        self.assertIsNotNone(match, text[:200])
        updated = datetime.datetime.strptime(match.group(1), "%Y-%m-%dT%H:%M:%S")
        slack = datetime.timedelta(seconds=5)
        self.assertGreaterEqual(updated, self.before.replace(microsecond=0) - slack)
        self.assertLessEqual(updated, utc_now() + slack)
        last_wake = section(text, "Last wake")
        self.assertIsNotNone(last_wake, text)
        self.assertTrue(last_wake.startswith(wake), last_wake)
        self.assertIn("DONE f is complete", last_wake)
        digest = [m.group(1) for m in map(TRUST_RE.match, done.stdout.splitlines()) if m][-1]
        resume = section(text, "Resume")
        self.assertEqual(resume, "FLOW_TRUST=%s FLOW_SESSION=%s feature-flow drive f" % (digest, fx.token))
        stands = section(text, "Where the run stands")
        status = subprocess.run([sys.executable, str(ROOT / "scripts" / "flow-status.py"), "f"], cwd=str(fx.repo.dir),
                                stdout=subprocess.PIPE, universal_newlines=True).stdout
        rows = [" ".join(line.split()) for line in status.splitlines() if line.strip()]
        self.assertTrue(rows, status)
        for row in rows:
            self.assertIn(row, " ".join(stands.split()))
        self.assertIn(FOLLOWUP, section(text, "Open follow-ups"))

    def test_the_handoff_file_is_readable_by_its_owner_only(self):
        if os.name == "nt":
            self.skipTest("no file modes here")
        fx = self.start()
        done = fx.drive("--launcher", fx.fake())
        self.one_wake(done, "done")
        self.assertEqual(stat.S_IMODE(os.stat(str(fx.repo.path(HANDOFF))).st_mode), 0o600)

    # - [ ] Before the `WAKE` line, `drive` prints `TRUST <digest>`: the digest of its last conductor call, for
    #   the orchestrator's next one.
    def test_a_trust_line_comes_right_before_the_wake_line(self):
        fx = self.start()
        done = fx.drive("--launcher", fx.fake())
        self.one_wake(done, "done")
        lines = done.stdout.rstrip("\n").splitlines()
        self.assertRegex(lines[-2], TRUST_RE.pattern, brief(done))
        self.assertTrue(lines[-1].startswith("WAKE "), lines[-2:])
        self.assertNotEqual(lines[-2].split()[1], fx.digest, "the digest did not move past start's")
        # a follow-up call with that digest is trusted: the conductor answers with a TRUST line again
        fx.digest = lines[-2].split()[1]
        self.assertTrue(fx.conductor("next"))


if __name__ == "__main__":
    unittest.main()
