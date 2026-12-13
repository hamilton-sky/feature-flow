"""Story 4: a mistyped `--after-build` ticket stops with its cause, never with the tampering message.

Driven through scripts/flow-trust.py the way the project's own trust tests drive it (tests/py/test_trust_runner.py)."""

import hashlib
import subprocess
import unittest

import acc_support  # noqa: F401  (puts tests/py and the repo on sys.path)
import test_trust_runner as ttr  # the project's own trust-runner fixtures

BASE_COMMIT = "40ae146063113281a070e11cb8c644015f633eab"
CHANGED = "flow files changed since the last step"
PINNED = ("skills/feature-flow/SKILL.md", "adapters/codex/feature-flow/SKILL.md",
          ".claude/skills/feature-flow/SKILL.md", ".agents/skills/feature-flow/SKILL.md",
          "feature_flow/commands/blocks.py")


class AfterBuildStops(ttr.FlowEditBase):
    """A flow-edit build (the flow files changed), then `next` through the runner with a bad `--after-build`."""

    def stopped(self, ticket, sha=None):
        base = self.build()
        rc, out, err = self.trust("--after-build", ticket, sha or base, "f", "next",
                                  FLOW_TRUST=self.digest, FLOW_SESSION=self.token)
        lines = out.splitlines()
        self.assertEqual(rc, 1, (out, err))
        stop = next((line for line in lines if line.startswith("STOP")), None)
        self.assertIsNotNone(stop, (out, err))
        return base, stop, out

    def check_cause(self, ticket, sha, stop, out):
        # spec: the STOP line says it cannot read that ticket at that sha and shows the right form
        self.assertIn("cannot read the ticket %s" % ticket, stop)
        self.assertIn(sha[:12], stop)
        self.assertIn("--after-build <ticket path> <sha>", stop)
        self.assertNotIn(CHANGED, out)
        # spec: no flow edit is accepted and the conductor does not run
        self.assertFalse(any(line.startswith(("FLOW-EDIT", "REVIEW", "BUILD", "TRUST")) for line in out.splitlines()), out)

    # - When the flow files changed ... and the ticket named after `--after-build` cannot be read at `<sha>` (a ticket
    #   number such as `07`, ...), `scripts/flow-trust.py` exits 1 and prints a `STOP` line that says it cannot read
    #   that ticket at that sha and shows the form `--after-build <ticket path> <sha>`.
    def test_a_ticket_number_stops_naming_the_cause_and_the_right_form(self):
        base, stop, out = self.stopped("01")
        self.check_cause("01", base, stop, out)

    # - ... (a ticket number such as `07`, a missing path, ...)
    def test_a_missing_path_stops_naming_the_cause(self):
        missing = "plans/f/tasks/99-missing.md"
        base, stop, out = self.stopped(missing)
        self.check_cause(missing, base, stop, out)

    # - ... (..., a path outside the repo, ...) and the edge case `--after-build ../outside.md <sha>`
    def test_a_path_outside_the_repo_stops_naming_the_cause(self):
        base, stop, out = self.stopped("../outside.md")
        self.check_cause("../outside.md", base, stop, out)

    # - ... (..., or a sha that is not a commit) and the edge case "a sha that is not hex"
    def test_a_sha_that_is_not_hex_stops_naming_the_cause(self):
        base, stop, out = self.stopped(ttr.T1, sha="not-a-sha")
        self.check_cause(ttr.T1, "not-a-sha", stop, out)

    # - ... a sha that is not a commit
    def test_a_sha_that_is_not_a_commit_stops_naming_the_cause(self):
        sha = "0123456789abcdef0123456789abcdef01234567"
        base, stop, out = self.stopped(ttr.T1, sha=sha)
        self.check_cause(ttr.T1, sha, stop, out)


class Pins(unittest.TestCase):
    # - The skills that pin the sha256 of `scripts/flow-trust.py` pin the new one, and the skills run it.
    def test_every_pin_is_the_sha256_of_the_changed_flow_trust(self):
        root = acc_support.ROOT
        current = (root / "scripts" / "flow-trust.py").read_bytes()
        old = subprocess.run(["git", "show", "%s:scripts/flow-trust.py" % BASE_COMMIT], cwd=str(root),
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout
        self.assertTrue(old, "cannot read scripts/flow-trust.py at %s" % BASE_COMMIT)
        self.assertTrue(current != old, "scripts/flow-trust.py is unchanged: the new STOP is not written yet")
        sha = hashlib.sha256(current.replace(b"\r\n", b"\n")).hexdigest()
        for rel in PINNED:
            text = (root / rel).read_text(encoding="utf-8")
            self.assertIn(sha, text, "%s does not pin the sha256 of the current scripts/flow-trust.py" % rel)
        for rel in PINNED[:4]:
            self.assertIn("flow-trust.py", (root / rel).read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
