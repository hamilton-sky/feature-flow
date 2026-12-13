"""Story 1: `feature-flow drive f --launcher fake:<script>` runs every routine step itself."""

import unittest

from fixture import Fixture, T1, T2, brief, wake_lines

PO_ANSWER = "Use the cache module, not store.py."


class RoutineRun(unittest.TestCase):
    def run_drive(self, scenario=None, **env):
        fx = Fixture(self, scenario, env=env)
        fx.start()
        done = fx.drive("--launcher", fx.fake())
        return fx, done

    def assert_reached_done(self, done):
        self.assertEqual(done.returncode, 0, brief(done))
        wakes = wake_lines(done.stdout)
        self.assertEqual(len(wakes), 1, brief(done))
        self.assertTrue(wakes[0].startswith("WAKE done: "), wakes)
        self.assertEqual(done.stdout.rstrip("\n").splitlines()[-1], wakes[0], brief(done))

    # - [ ] On a fixture plan of two tickets where the fake builder resolves each ticket and the fake reviewer
    #   passes each review, `feature-flow drive f --launcher fake:<script>` exits 0. Its output has exactly one
    #   `WAKE` line, `WAKE done: ...`, and it is the last line. Both tickets are `Status: resolved`.
    def test_two_tickets_reach_done_with_one_wake_line_last_and_both_resolved(self):
        fx, done = self.run_drive()
        self.assert_reached_done(done)
        for ticket in (T1, T2):
            self.assertIn("Status: resolved", fx.read(ticket), ticket)

    # - [ ] The fake launcher was called for every role the conductor asked for (builder, reviewer, and the
    #   scouts when the run has them), each role other than a scout with a prompt that only names a
    #   `PROMPT-FILE` path and its sha256.
    def test_the_fake_launcher_was_called_for_builder_reviewer_and_scouts(self):
        fx, done = self.run_drive()
        self.assert_reached_done(done)
        counts = fx.counts()
        self.assertEqual(counts.get("ticket-builder"), 2, counts)
        self.assertGreaterEqual(counts.get("ticket-reviewer", 0), 2, counts)
        self.assertGreaterEqual(counts.get("flow-scout", 0), 1, counts)

    def test_each_role_other_than_a_scout_gets_a_prompt_that_only_names_a_prompt_file_and_its_sha256(self):
        fx, done = self.run_drive()
        self.assert_reached_done(done)
        roles = [c for c in fx.calls() if c["agent"] != "flow-scout"]
        self.assertTrue(roles, "no role was started")
        for call in roles:
            self.assertTrue(call["prompt_file_ok"], call)
            self.assertLess(len(call["prompt"]), 600, call["agent"])
            self.assertIn(".feature-flow/state/", call["prompt"], call["agent"])

    # - [ ] When the fake reviewer answers FAIL on the first review of ticket 01, the fake builder is started a
    #   second time for ticket 01, and the run still reaches `WAKE done` with exactly one `WAKE` line.
    def test_a_reviewer_fail_is_rebuilt_by_drive_and_the_run_reaches_done(self):
        fx, done = self.run_drive({"review_fails": [1]})
        self.assert_reached_done(done)
        counts = fx.counts()
        self.assertEqual(counts.get("build:01-a.md"), 2, counts)
        self.assertEqual(counts.get("ticket-builder"), 3, counts)

    # - [ ] When the fake builder writes a `## Ask: po` section into its ticket, the fake launcher is started as
    #   `flow-po`, its reply is recorded, ticket 01 is built again with the answer, and the run reaches
    #   `WAKE done` with exactly one `WAKE` line.
    def test_a_po_question_is_routed_to_flow_po_answered_and_the_ticket_built_again(self):
        fx, done = self.run_drive({"builder_asks": {"01-a.md": "po"}, "po_answer": PO_ANSWER})
        self.assert_reached_done(done)
        counts = fx.counts()
        self.assertEqual(counts.get("flow-po"), 1, counts)
        self.assertEqual(counts.get("build:01-a.md"), 2, counts)
        self.assertIn(PO_ANSWER, fx.read(T1))
        self.assertIn("Status: resolved", fx.read(T1))

    # - [ ] Agents started by `drive` do not see `FLOW_SESSION` or `FLOW_TRUST` in their environment.
    def test_agents_do_not_see_flow_session_or_flow_trust(self):
        fx, done = self.run_drive()
        self.assert_reached_done(done)
        calls = fx.calls()
        self.assertTrue(calls)
        for call in calls:
            self.assertFalse(call["has_session"], call["agent"])
            self.assertFalse(call["has_trust"], call["agent"])


if __name__ == "__main__":
    unittest.main()
