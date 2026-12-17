"""Small fixes from the 0.59.0 review: a plan checked out with git's line-ending conversion still starts (and a real
edit still does not), a flow's `after_tickets: 2.0` counts as 2, `feature-flow config` shows the session limit the
run uses, and the checkpoint blames the ticket that started the failure HEAD has, saying when it is not sure."""

import importlib.util
import os
import sys
import unittest
from io import StringIO
from unittest.mock import Mock, patch

from helpers import ROOT, Repo

sys.path.insert(0, str(ROOT))

from feature_flow.commands import config
from feature_flow.conductor import checkpoint
from feature_flow.conductor.handlers.session_steps import _handoff

HAS_SCHEMA = importlib.util.find_spec("jsonschema") is not None
if HAS_SCHEMA:
    import test_block_admission_v3 as v3


@unittest.skipUnless(HAS_SCHEMA, "requires the optional blocks extra")
class LineEndings(unittest.TestCase):
    """FF-06."""

    def checkout_with_crlf(self):
        fixture = v3.AdmitVersionThree()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        fixture.repo.git("config", "core.autocrlf", "true")
        fixture.write(v3.mode_flow_v3("careful"))
        fixture.repo.path(v3.FLOW).unlink()
        fixture.repo.git("checkout", "--", v3.FLOW)
        self.assertIn(b"\r\n", fixture.repo.path(v3.FLOW).read_bytes())
        self.assertFalse(fixture.repo.git("status", "--porcelain"))
        return fixture

    def test_config_uses_the_approved_handoff_and_explicit_override(self):
        fixture = v3.AdmitVersionThree()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        from test_block_floor_v3 import extra
        flow = v3.mode_flow_v3("careful")
        flow["steps"].append(extra("handoff", after_tickets=2))
        fixture.write(flow)
        self.assertTrue(fixture.run_flow("start").startswith("OK "))
        old = os.getcwd()
        self.addCleanup(os.chdir, old)
        os.chdir(fixture.repo.dir)
        for overrides, value, source in (({}, 2, "approved"), ({"FLOW_TICKETS_PER_SESSION": "5"}, 5,
                                                           "FLOW_TICKETS_PER_SESSION=5")):
            env = {k: v for k, v in os.environ.items() if not k.startswith("FLOW_")}
            output = StringIO()
            with patch.dict(os.environ, dict(env, FLOW_DRIVER="agent", **overrides), clear=True):
                self.assertEqual(config.main(["f"], out=output), 0)
            row = next(line for line in output.getvalue().splitlines() if "tickets per session" in line)
            self.assertIn(" %d " % value, row)
            self.assertIn(source, row)

    def test_a_clean_checkout_with_crlf_conversion_starts(self):
        fixture = self.checkout_with_crlf()
        self.assertTrue(fixture.run_flow("start").startswith("OK "))

    def test_a_real_edit_under_crlf_conversion_is_still_refused(self):
        fixture = self.checkout_with_crlf()
        path = fixture.repo.path(v3.FLOW)
        path.write_bytes(path.read_bytes().replace(b'"careful"', b'"small"', 1))
        self.assertIn("must match the committed plan", fixture.run_flow("start", want=1))

    def test_discard_compares_and_restores_by_git_checkout_bytes(self):
        from types import SimpleNamespace
        from feature_flow.conductor import block_commit
        fixture = self.checkout_with_crlf()
        repo = fixture.repo
        c = SimpleNamespace(top=repo.path("."))
        rel = v3.FLOW
        on_disk = repo.path(rel).read_bytes()
        committed = on_disk.replace(b"\r\n", b"\n")
        self.assertTrue(block_commit.same_as_committed(c, rel, on_disk, committed))
        self.assertFalse(block_commit.same_as_committed(c, rel, on_disk + b"x\r\n", committed))
        self.assertEqual(block_commit._checked_out(c, "HEAD", rel, committed), on_disk)
        repo.path(rel).write_bytes(block_commit._checked_out(c, "HEAD", rel, committed))
        self.assertFalse(repo.git("status", "--porcelain"))


class IntegralNumbers(unittest.TestCase):
    """FF-08."""

    def handed_off(self, value, given=False, done=2):
        c = Mock(per_session=5)
        c.settings.per_session_given = given
        c.num.return_value = done
        c.handoff.return_value = "HANDOFF"
        _handoff(c, {"inputs": {"after_tickets": value}}, {"stage": "handoff"})
        return c.handoff.called, c.per_session

    def test_two_and_two_point_oh_behave_the_same(self):
        self.assertEqual(self.handed_off(2), (True, 2))
        self.assertEqual(self.handed_off(2.0), (True, 2))
        self.assertEqual(self.handed_off(1.0, done=1), (True, 1))
        self.assertEqual(self.handed_off(64.0, done=2), (False, 64))

    def test_fractions_booleans_and_by_mode_keep_the_mode_limit(self):
        for value in (2.5, True, "by-mode", None):
            with self.subTest(value=value):
                self.assertEqual(self.handed_off(value), (False, 5))

    def test_an_explicit_setting_wins(self):
        self.assertEqual(self.handed_off(2.0, given=True), (False, 5))


class ConfigSessionLimit(unittest.TestCase):
    """FF-15."""

    def row(self, extra=None, saved=None):
        repo = Repo()
        self.addCleanup(repo.close)
        repo.path("plans/f/commands.md").write_text("Mode: careful\n", encoding="utf8")
        if saved:
            state = repo.path(".feature-flow/state/flow-f.state")
            state.parent.mkdir(parents=True, exist_ok=True)
            state.write_text("driver=%s\n" % saved, encoding="utf8")
        env = {k: v for k, v in os.environ.items() if not k.startswith("FLOW_")}
        env.update(FLOW_DIR=str(repo.dir / "plans"), **(extra or {}))
        output = StringIO()
        old = os.getcwd()
        os.chdir(str(repo.dir))
        try:
            with patch.dict(os.environ, env, clear=True):
                self.assertEqual(config.main(["f"], out=output), 0)
        finally:
            os.chdir(old)
        return next(line for line in output.getvalue().splitlines() if "tickets per session" in line)

    def test_an_agent_driver_shows_no_handoffs_and_why(self):
        row = self.row({"FLOW_DRIVER": "agent"})
        self.assertIn("no handoffs", row)
        self.assertIn("FLOW_DRIVER=agent", row)

    def test_a_saved_agent_driver_counts_too(self):
        row = self.row(saved="agent")
        self.assertIn("no handoffs", row)
        self.assertIn("saved driver", row)

    def test_a_person_gets_the_mode_limit(self):
        row = self.row()
        self.assertIn(" 3 ", row)
        self.assertIn("mode careful", row)

    def test_an_explicit_limit_wins_for_an_agent(self):
        row = self.row({"FLOW_DRIVER": "agent", "FLOW_TICKETS_PER_SESSION": "4"})
        self.assertIn(" 4 ", row)
        self.assertIn("FLOW_TICKETS_PER_SESSION=4", row)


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
