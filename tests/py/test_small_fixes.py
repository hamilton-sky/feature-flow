"""Small fixes from the 0.59.0 review: `skywrights config` shows the session limit the run uses, and the checkpoint
blames the ticket that started the failure HEAD has, saying when it is not sure."""

import os
import sys
import unittest
from io import StringIO
from unittest.mock import Mock, patch

import helpers
from helpers import ROOT, Repo

sys.path.insert(0, str(ROOT))

from skywrights.commands import config
from skywrights.conductor import checkpoint


class ConfigSessionLimit(unittest.TestCase):
    """FF-15."""

    def row(self, extra=None, saved=None):
        repo = Repo()
        self.addCleanup(repo.close)
        repo.path("plans/f/commands.md").write_text("Mode: careful\n", encoding="utf8")
        if saved:
            state = repo.path(".skywrights/state/flow-f.state")
            state.parent.mkdir(parents=True, exist_ok=True)
            state.write_text("driver=%s\n" % saved, encoding="utf8")
        env = helpers.clean_environ()
        env.update(dir=str(repo.dir / "plans"), **(extra or {}))
        output = StringIO()
        old = os.getcwd()
        os.chdir(str(repo.dir))
        try:
            with patch.dict(os.environ, helpers.pack(env), clear=True):
                self.assertEqual(config.main(["f"], out=output), 0)
        finally:
            os.chdir(old)
        return next(line for line in output.getvalue().splitlines() if "tickets per session" in line)

    def test_an_agent_driver_shows_no_handoffs_and_why(self):
        row = self.row({"driver": "agent"})
        self.assertIn("no handoffs", row)
        self.assertIn("driver=agent", row)

    def test_a_saved_agent_driver_counts_too(self):
        row = self.row(saved="agent")
        self.assertIn("no handoffs", row)
        self.assertIn("saved driver", row)

    def test_a_person_gets_the_mode_limit(self):
        row = self.row()
        self.assertIn(" 3 ", row)
        self.assertIn("mode careful", row)

    def test_an_explicit_limit_wins_for_an_agent(self):
        row = self.row({"driver": "agent", "tickets_per_session": "4"})
        self.assertIn(" 4 ", row)
        self.assertIn("tickets_per_session=4", row)


def red(test):
    return "gate: Test failed after #s. the last lines of its output:\nFAIL: %s\n" % test

    def test_no_git_to_run_still_shows_the_settings(self):
        with patch.object(config.git, "toplevel", side_effect=FileNotFoundError("git")):
            self.assertIsNone(config._toplevel())


class CheckpointBlame(unittest.TestCase):
    """FF-09: four deferred tickets; gates[i] is the report at ticket i's end, "" when green."""

    def blame(self, gates, head):
        ends = [("0%d" % (i + 1), "base", "path%d" % i, "sha%d" % i) for i in range(len(gates))]
        calls = []

        def gate_at(c, sha, base):
            calls.append(sha)
            report = gates[int(sha[3:])]
            return ("gate (full)" if report else None), report

        c = Mock(st={})
        with patch.object(checkpoint, "gate_at", gate_at), patch.object(checkpoint.git, "_git"):
            (item, sure) = checkpoint.blame_gate(c, ends, "base", "main", head)
        return item[0], sure, len(calls), len(set(calls))

    def test_a_monotonic_failure_blames_the_ticket_that_turned_it_red(self):
        num, sure, runs, distinct = self.blame(["", "", red("t_a"), red("t_a")], red("t_a"))
        self.assertEqual((num, sure), ("03", True))
        self.assertEqual(runs, distinct)  # no end is gated twice

    def test_a_late_failure_after_a_recovery_is_blamed_on_the_late_ticket(self):
        self.assertEqual(self.blame([red("t_a"), "", "", red("t_b")], red("t_b"))[:2], ("04", True))

    def test_a_fixed_failure_is_not_blamed_for_a_different_later_one(self):
        self.assertEqual(self.blame([red("t_a"), red("t_a"), "", red("t_b")], red("t_b"))[:2], ("04", True))

    def test_a_failure_only_at_head_is_the_last_ticket_and_unsure(self):
        self.assertEqual(self.blame(["", "", "", ""], red("t_c"))[:2], ("04", False))

    def test_uncertain_checkpoint_keeps_tickets_and_review_budget(self):
        c = Mock(st={}, all={})
        c.deferred.return_value = [("01", "base")]
        with patch.object(checkpoint.git, "is_clean", return_value=True), \
                patch.object(checkpoint.git, "_git", return_value=Mock(stdout="main")), \
                patch.object(checkpoint.buildchecks.Gate, "run", return_value=("full gate", "failure", [])), \
                patch.object(checkpoint, "ticket_ends", return_value=[("01", "base", "path", "sha")]), \
                patch.object(checkpoint, "gate_at", return_value=(None, "")), \
                patch.object(checkpoint, "reopen") as reopen:
            with self.assertRaisesRegex(checkpoint.Stop, "could not be attributed"):
                checkpoint.run(c, only=["01"])
        reopen.assert_not_called()
        self.assertNotIn("checkpoint_round", c.all)

    def test_a_failure_unlike_heads_everywhere_is_unsure(self):
        self.assertEqual(self.blame([red("t_a"), red("t_a"), red("t_a"), red("t_a")], red("t_z"))[1], False)

    def test_numeric_test_ids_survive_volatile_locations_and_times(self):
        earlier, later = red("test_http_400"), red("test_http_500")
        self.assertEqual(self.blame([earlier, earlier, "", later], later)[:2], ("04", True))
        self.assertTrue(checkpoint.same_failure(red("test_400 (case.py:12, line 7, 0.5s)"),
                                                red("test_400 (case.py:23, line 9, 1.3s)")))

    def test_path_checks_with_spaces_are_distinct_failures(self):
        self.assertFalse(checkpoint.same_failure("gate: Check apps/My App/ failed after 1s.",
                                                 "gate: Check apps/My API/ failed after 1s."))

    def test_same_failure_ignores_numbers_and_needs_the_same_command(self):
        self.assertTrue(checkpoint.same_failure("gate: Test failed after 3s.\nFAIL: x (12 ms)",
                                                "gate: Test failed after 9s.\nFAIL: x (40 ms)"))
        self.assertFalse(checkpoint.same_failure("gate: Lint failed after 3s.\n", "gate: Test failed after 3s.\n"))


if __name__ == "__main__":
    unittest.main()
