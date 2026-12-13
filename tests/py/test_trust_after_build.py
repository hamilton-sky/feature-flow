"""--after-build with a ticket the runner cannot read at the sha stops with that cause, not as tampering."""

import unittest

import helpers
from test_trust_runner import CHANGED, T1, TRUST, FlowEditBase

UNREADABLE = "0123456789abcdef0123456789abcdef01234567"


class Unreadable(FlowEditBase):
    def stopped(self, ticket, sha=None):
        base = self.build()
        sha = sha or base
        rc, out, err = self.trust("--after-build", ticket, sha, "f", "next",
                                  FLOW_TRUST=self.digest, FLOW_SESSION=self.token)
        self.assertEqual(rc, 1, (out, err))
        lines = out.splitlines()
        self.assertEqual(len(lines), 1, (out, err))
        stop = lines[0]
        self.assertTrue(stop.startswith("STOP "), stop)
        self.assertIn("cannot read the ticket %s at %s" % (ticket, sha), stop)
        self.assertIn("--after-build <ticket path> <sha>", stop)
        self.assertNotIn("flow files changed since the last step", out)
        self.assertFalse(any(line.startswith(("FLOW-EDIT", "TRUST", "REVIEW", "BUILD")) for line in lines), out)

    def test_a_ticket_number_stops_with_the_cause(self):
        self.stopped("01")

    def test_a_missing_path_stops_with_the_cause(self):
        self.stopped("plans/f/tasks/99-missing.md")

    def test_a_path_outside_the_repo_stops_with_the_cause(self):
        self.stopped("../outside.md")

    def test_an_absolute_path_outside_the_repo_stops_with_the_cause(self):
        self.stopped(str(self.repo.dir.parent / "outside.md"))

    def test_a_sha_that_is_not_hex_stops_with_the_cause(self):
        self.stopped(T1, sha="not-a-sha")

    def test_a_sha_that_is_not_a_commit_stops_with_the_cause(self):
        self.stopped(T1, sha=UNREADABLE)


class Readable(FlowEditBase):
    def test_a_readable_ticket_with_the_floor_line_is_accepted(self):
        base = self.build()
        rc, lines, err = self.after_build(base)
        self.assertEqual(rc, 0, (lines, err))
        self.assertRegex(lines[0], TRUST)
        self.assertEqual(lines[1], "FLOW-EDIT feature_flow/verify/floorguard.py")


class ReadableWithoutFloor(FlowEditBase):
    floor = False

    def test_a_readable_ticket_without_the_floor_line_gets_todays_refusal(self):
        base = self.build()
        rc, lines, err = self.after_build(base)
        self.assertStopped(rc, lines, err)
        self.assertNotIn("cannot read the ticket", "\n".join(lines))


class NoChange(FlowEditBase):
    def test_with_no_change_a_ticket_number_is_accepted_and_ignored(self):
        rc, out, err = self.trust("--after-build", "07", "not-a-sha", "f", "start", FLOW_TRUST="new")
        self.assertEqual(rc, 0, (out, err))
        self.assertRegex(out.splitlines()[1], r"^OK ")


if __name__ == "__main__":
    unittest.main()
