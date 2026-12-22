"""Who answers a stop: one table, keyed by stop kind, for `skywrights run` in both execution modes. The fixtures use
a fake launcher and a stdin that is not a terminal, so "the person" is the caller of `run`: the result JSON and the exit
code are what it relays, and `run --resume <feature> --answer TEXT` is how it answers."""

import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import helpers
from test_drive import SLEEPY, Fixture, T1, T2
from test_drive_unattended import WRAPPER, seen

sys.path.insert(0, str(helpers.ROOT))
from skywrights.commands import decisions, stop_policy
from skywrights.conductor.policy import engineering

CI, PERSON = decisions.Mode.CI, decisions.Mode.INTERACTIVE


def alive(pid):
    if sys.platform == "win32":
        found = subprocess.run(["tasklist", "/FI", "PID eq %d" % pid, "/NH"], capture_output=True, text=True).stdout
        return str(pid) in found
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    try:  # a finished child of a finished parent can linger as a zombie until init reaps it
        with open("/proc/%d/stat" % pid) as handle:
            return handle.read().split(") ", 1)[1][:1] != "Z"
    except OSError:
        return True


def stop_pid(pid):
    if alive(pid):
        if sys.platform == "win32":
            subprocess.run(["taskkill", "/F", "/PID", str(pid)], capture_output=True)
        else:
            os.kill(pid, signal.SIGKILL)


def wake(reason, text="", line=""):
    return SimpleNamespace(reason=reason, text=text, line=line)


class Table(unittest.TestCase):
    def test_the_table_is_the_agreed_one(self):
        self.assertEqual(stop_policy.TABLE, {
            "question": ("person", "SKYWRIGHTS_ON_ASK_USER"), "repair": ("person", "SKYWRIGHTS_ON_REPAIR"),
            "replan": ("person", "stop"), "plan_approval": ("person", "digest"),
            "engineering_approval": ("person", "stop"), "pause": ("person", "stop"), "spawn": ("skill", "stop"),
            "stop": ("person", "stop")})

    def test_a_wake_has_one_kind(self):
        gap = "01 is still unresolved after 2 attempts"
        for found, expected in ((wake("ask-user", "01 asks you: which. answer it"), "question"),
                                (wake("ask-user", engineering.APPROVAL + " x"), "engineering_approval"),
                                (wake("stop", gap), "repair"), (wake("replan", "fix the plan (replan-prompt repair)"), "repair"),
                                (wake("replan", "re-plan"), "replan"), (wake("limit"), "pause"), (wake("time"), "pause"),
                                (wake("handoff"), "pause"), (wake("spawn"), "spawn"), (wake("stop", "x"), "stop"),
                                (wake("launcher"), "stop"), (wake("stop", engineering.BLOCKED), "stop"),
                                (wake("ask-user", engineering.INVALID), "stop")):
            self.assertEqual(stop_policy.kind(found), expected, (found.reason, found.text))

    def test_ci_follows_its_settings_and_a_person_is_never_answered_for(self):
        for ask in ("stop", "po"):
            for repair in ("stop", "allow"):
                policy = {"SKYWRIGHTS_ON_ASK_USER": ask, "SKYWRIGHTS_ON_REPAIR": repair}
                self.assertEqual(stop_policy.answerer(CI, "question", policy), ask)
                self.assertEqual(stop_policy.answerer(CI, "repair", policy), repair)
                self.assertEqual(stop_policy.answerer(PERSON, "question", policy), "person")
                self.assertEqual(stop_policy.answerer(PERSON, "repair", policy), "person")
                for stop in ("replan", "engineering_approval", "pause", "stop"):
                    self.assertEqual(stop_policy.answerer(CI, stop, policy), "stop", stop)
                    self.assertEqual(stop_policy.answerer(PERSON, stop, policy), "person", stop)
                self.assertEqual(stop_policy.answerer(CI, "plan_approval", policy), "digest")
                self.assertEqual(stop_policy.answerer(CI, "spawn", policy), "stop")
                self.assertEqual(stop_policy.answerer(PERSON, "spawn", policy), "skill")

    def answers(self, mode, ask="po", repair="allow"):
        answers = stop_policy.Answers.__new__(stop_policy.Answers)
        answers.mode, answers.d = mode, SimpleNamespace(top=None, feature="f")
        answers.policy = {"SKYWRIGHTS_ON_ASK_USER": ask, "SKYWRIGHTS_ON_REPAIR": repair}
        return answers

    def test_an_interactive_run_never_answers_for_the_person(self):
        asked = wake("ask-user", "x", "STOP 01 asks you: which way. answer it at the end of plans/f/tasks/01-a.md "
                                       "under `## Consulted (user)`")
        gap = wake("stop", "01 is still unresolved after 2 attempts")
        answers = self.answers(PERSON)
        answers.assume, answers.repair = mock.Mock(), mock.Mock()
        with mock.patch.object(decisions.sys, "stdin", mock.Mock(isatty=lambda: False)):
            for found in (asked, gap, wake("replan"), wake("limit"), wake("spawn"), wake("ask-user", engineering.APPROVAL)):
                self.assertFalse(answers.handle(found), found.reason)
        answers.assume.assert_not_called()
        answers.repair.assert_not_called()

    def test_a_person_at_a_terminal_answers_a_question_and_the_run_carries_on(self):
        asked = wake("ask-user", "x", "STOP 01 asks you: which way. answer it at the end of plans/f/tasks/01-a.md "
                                       "under `## Consulted (user)`")
        answers = self.answers(PERSON)
        answers.write = mock.Mock(return_value=True)
        with mock.patch.object(decisions, "ask", return_value="the cache"):
            self.assertTrue(answers.handle(asked))
        answers.write.assert_called_once_with("plans/f/tasks/01-a.md", "01", "the cache", "Answered by the person: ")
        with mock.patch.object(decisions, "ask", return_value=""):
            self.assertFalse(answers.handle(asked))

    def test_the_persons_repair_yes_answers_the_one_repair_in_either_mode_and_is_used_once(self):
        gap = wake("stop", "01 is still unresolved after 2 attempts")
        for mode in (PERSON, CI):
            with self.subTest(mode=mode):
                answers = self.answers(mode, ask="stop", repair="stop")
                answers.repair_yes = True
                answers.repair = mock.Mock(return_value=True)
                with mock.patch.object(decisions.sys, "stdin", mock.Mock(isatty=mock.Mock(side_effect=AssertionError))):
                    self.assertTrue(answers.handle(gap))
                answers.repair.assert_called_once_with(gap)
                with mock.patch.object(decisions.sys, "stdin", mock.Mock(isatty=lambda: False)):
                    self.assertFalse(answers.handle(gap))
                answers.repair.assert_called_once_with(gap)

    def test_the_repair_yes_answers_nothing_but_a_plan_gap(self):
        asked = wake("ask-user", "01 asks you: which. answer it")
        answers = self.answers(PERSON)
        answers.repair_yes = True
        answers.repair = mock.Mock()
        with mock.patch.object(decisions.sys, "stdin", mock.Mock(isatty=lambda: False)):
            for found in (asked, wake("replan", "re-plan"), wake("limit"), wake("stop", "x")):
                self.assertFalse(answers.handle(found), found.reason)
        answers.repair.assert_not_called()
        self.assertTrue(answers.repair_yes)

    def test_a_repair_needs_a_stop_that_said_the_plan_has_a_gap(self):
        with tempfile.TemporaryDirectory() as folder:
            state = Path(folder) / ".skywrights" / "state"
            state.mkdir(parents=True)
            with self.assertRaises(ValueError):
                stop_policy.repair_pending(folder, "f")
            for line, waiting in (("STOP 01 is still unresolved after 2 attempts", True),
                                  ("STOP 01 asks you: which. answer it", False),
                                  ("DONE f is complete", False)):
                (state / "result-f.json").write_text(json.dumps({"line": line}), encoding="utf-8")
                if waiting:
                    stop_policy.repair_pending(folder, "f")
                else:
                    with self.assertRaises(ValueError):
                        stop_policy.repair_pending(folder, "f")

    def test_ci_does_not_wait_for_a_terminal(self):
        answers = self.answers(CI, ask="stop", repair="stop")
        with mock.patch.object(decisions.sys, "stdin", mock.Mock(isatty=mock.Mock(side_effect=AssertionError))):
            self.assertFalse(answers.handle(wake("ask-user", "01 asks you: which")))
            self.assertFalse(answers.handle(wake("stop", "01 is still unresolved after 2 attempts")))


def fixture(test, scenario=None, **extra):
    fx = Fixture(test, scenario, **extra)
    (fx.fake_dir / "real_agent.py").write_text(fx.script.read_text(encoding="utf-8"), encoding="utf-8")
    fx.script.write_text(WRAPPER, encoding="utf-8")
    return fx


ASKS = {"builder_asks": {"02-b.md": "user"}, "po_last": "ANSWER: USER"}


class Runs(unittest.TestCase):
    """The same stop gives the same exit code and the same result file in both modes."""

    def run_run(self, fx, *args, ci, **env):
        argv = [sys.executable, "-m", "skywrights", "run", "--launcher", fx.fake(), *args]
        if ci:
            argv.insert(4, "--non-interactive")
        done = subprocess.run(argv, env=fx.env(**env), cwd=fx.repo.dir, stdin=subprocess.DEVNULL, capture_output=True,
                              text=True, timeout=300)
        result = json.loads(done.stdout)
        self.assertEqual(result["exit_code"], done.returncode, done.stdout)
        self.assertEqual(result["execution_mode"], "ci" if ci else "interactive")
        return result

    def approved(self, fx, ci, **env):
        digest = self.run_run(fx, "--plan", "plans/f", "--dry-run", ci=ci, **env)["approval_digest"]
        return self.run_run(fx, "--plan", "plans/f", "--approve", digest, ci=ci, **env)

    def test_a_question_stops_a_person_run_even_when_ci_would_ask_the_po(self):
        stopped = {}
        for ci in (False, True):
            fx = fixture(self, ASKS)
            stopped[ci] = self.approved(fx, ci, SKYWRIGHTS_ON_ASK_USER="po" if not ci else "stop")
            self.assertEqual((stopped[ci]["exit_code"], stopped[ci]["status"]), (10, "clarification_required"))
            self.assertFalse(any(call["unattended"] for call in seen(fx)))
        self.assertEqual(set(stopped[True]) ^ set(stopped[False]), set())
        # test_drive_unattended.test_po_makes_the_final_call_and_it_is_logged_as_an_assumption covers a CI run
        # whose PO answers and finishes.

    def test_the_person_answers_with_resume_and_answer(self):
        for ci in (False, True):
            with self.subTest(ci=ci):
                fx = fixture(self, ASKS)
                self.assertEqual(self.approved(fx, ci)["exit_code"], 10)
                done = self.run_run(fx, "--resume", "f", "--answer", "Use the cache.", ci=ci)
                self.assertEqual((done["exit_code"], done["status"]), (0, "completed"), done)
                ticket = fx.read(T2)
                self.assertIn("## Consulted (user)\n\nAnswered by the person: Use the cache.", ticket)
                self.assertEqual(subprocess.run(["git", "status", "--porcelain", "plans"], cwd=fx.repo.dir,
                                                capture_output=True, text=True).stdout, "")

    def test_an_answer_still_lands_after_a_resume_that_found_the_question_unanswered(self):
        fx = fixture(self, ASKS)
        self.assertEqual(self.approved(fx, False)["exit_code"], 10)
        waiting = self.run_run(fx, "--resume", "f", ci=False)
        self.assertEqual((waiting["exit_code"], waiting["status"]), (12, "blocked"))
        self.assertIn("Waiting for a committed answer", fx.read(".skywrights/state/result-f.json"))
        done = self.run_run(fx, "--resume", "f", "--answer", "Use the cache.", ci=False)
        self.assertEqual((done["exit_code"], done["status"]), (0, "completed"), done)
        self.assertIn("Answered by the person: Use the cache.", fx.read(T2))

    def test_an_answer_needs_a_question_and_a_resume(self):
        fx = Fixture(self)
        self.assertEqual(self.run_run(fx, "--plan", "plans/f", "--answer", "x", ci=True)["exit_code"], 12)
        self.approved(fx, True)
        refused = self.run_run(fx, "--resume", "f", "--answer", "x", ci=True)
        self.assertEqual(refused["exit_code"], 12)

    def test_the_person_says_yes_to_one_repair_with_resume_and_repair(self):
        for ci in (False, True):
            with self.subTest(ci=ci):
                fx = fixture(self, {"builder_noop": True}, max_retries="1")
                stopped = self.approved(fx, ci)
                self.assertEqual((stopped["exit_code"], stopped["status"]), (12, "blocked"))
                self.assertFalse(any(call["agent"] == "feature-planner" for call in seen(fx)))
                self.assertEqual(self.run_run(fx, "--resume", "f", ci=ci)["exit_code"], 12)
                self.assertFalse(any(call["agent"] == "feature-planner" for call in seen(fx)))
                done = self.run_run(fx, "--resume", "f", "--repair", ci=ci)
                self.assertEqual((done["exit_code"], done["status"]), (0, "completed"), done)
                self.assertIn("plan(f): repair the plan", subprocess.run(
                    ["git", "log", "--format=%s"], cwd=fx.repo.dir, capture_output=True, text=True).stdout)
                self.assertEqual(len(json.loads(fx.read(".skywrights/state/unattended-f.json"))["repairs"]), 1)

    def test_a_repair_yes_keeps_the_repair_limit_and_the_no_relaxed_checks_rule(self):
        fx = fixture(self, {"builder_noop": True, "planner": "relax"}, max_retries="1")
        self.approved(fx, False)
        refused = self.run_run(fx, "--resume", "f", "--repair", ci=False)
        self.assertEqual(refused["exit_code"], 12)
        self.assertIn("Smoke:", fx.read("plans/f/commands.md"))
        fx = fixture(self, {"builder_noop": True}, max_retries="1", repair_max="0")
        self.approved(fx, False)
        capped = self.run_run(fx, "--resume", "f", "--repair", ci=False)
        self.assertEqual(capped["exit_code"], 12)
        self.assertFalse(any(call["agent"] == "feature-planner" for call in seen(fx)))

    def git(self, fx, *args):
        return subprocess.run(["git", *args], cwd=fx.repo.dir, capture_output=True, text=True, check=True).stdout

    def test_a_repair_that_widens_touches_waits_for_approval_and_leaves_the_approved_plan_usable(self):
        # Promise: a repair that changes the approved ticket is applied only after the person approves it, and
        # until then the approved plan still resumes. The planner widens 01's Touches: header (the documented
        # repair), which is inside the approved part of the ticket.
        fx = fixture(self, {"planner": "widen"}, max_retries="1")
        self.assertEqual(self.approved(fx, False)["exit_code"], 12)
        layout = fx.read(".skywrights/state/layout-f.json")
        asked = self.run_run(fx, "--resume", "f", "--repair", ci=False)
        self.assertEqual((asked["exit_code"], asked["status"]), (10, "approval_required"), asked)
        self.assertIn("repair-f.patch", asked["reason"])
        self.assertEqual(self.git(fx, "status", "--porcelain", "plans"), "")
        self.assertNotIn("Touches:", fx.read(T1))
        patch = fx.repo.path(".skywrights/state/repair-f.patch")
        self.assertIn("+Touches: work-01-a.txt", patch.read_text(encoding="utf-8"))
        self.assertEqual(fx.read(".skywrights/state/layout-f.json"), layout)
        # A new process resumes the original approved plan: it is not refused for changed inputs.
        again = self.run_run(fx, "--resume", "f", ci=False)
        self.assertNotIn("Approved inputs changed", again["reason"])
        self.assertNotEqual(again["status"], "approval_required", again)
        # The person accepts the repair: apply it, commit it, review it as an amendment, and the delivery finishes.
        self.git(fx, "apply", str(patch))
        self.git(fx, "commit", "-qam", "plan(f): accept the repair")
        preview = self.run_run(fx, "--resume", "f", "--amend", "--dry-run", ci=False)
        self.assertEqual(preview["exit_code"], 0, preview)
        done = self.run_run(fx, "--resume", "f", "--amend", "--approve", preview["approval_digest"], ci=False)
        self.assertEqual((done["exit_code"], done["status"]), (0, "completed"), done)
        self.assertIn("Touches: work-01-a.txt", fx.read(T1))
        self.assertIn("Status: resolved", fx.read(T1))

    def test_amend_revises_an_open_ticket_but_not_a_resolved_one(self):
        # Promise: after a clean handoff the planner may revise a ticket that has not been built yet (the re-plan
        # guide says to revise and fold open tickets), and the delivery continues with it. A built ticket stays fixed.
        fx = fixture(self)
        session = ("--tickets-per-session", "1")
        digest = self.run_run(fx, "--plan", "plans/f", *session, "--dry-run", ci=False)
        handoff = self.run_run(fx, "--plan", "plans/f", *session, "--approve", digest["approval_digest"], ci=False)
        self.assertEqual(handoff["exit_code"], 15, handoff)
        self.assertIn("Status: resolved", fx.read("plans/f/tasks/01-a.md"))
        resolved = fx.read("plans/f/tasks/01-a.md")
        fx.repo.path("plans/f/tasks/01-a.md").write_text(resolved.replace("body", "body, revised"), encoding="utf-8")
        self.git(fx, "commit", "-qam", "plan(f): revise a built ticket")
        refused = self.run_run(fx, "--resume", "f", *session, "--amend", "--dry-run", ci=False)
        self.assertEqual(refused["exit_code"], 12, refused)
        self.assertIn("not built yet", refused["reason"])
        self.git(fx, "revert", "--no-edit", "HEAD")
        text = fx.read(T2)
        fx.repo.path(T2).write_text(text.replace("body", "body, revised: also cache the result"), encoding="utf-8")
        self.git(fx, "commit", "-qam", "plan(f): revise open ticket 02")
        preview = self.run_run(fx, "--resume", "f", *session, "--amend", "--dry-run", ci=False)
        self.assertEqual(preview["exit_code"], 0, preview)
        done = self.run_run(fx, "--resume", "f", *session, "--amend", "--approve", preview["approval_digest"], ci=False)
        self.assertEqual((done["exit_code"], done["status"]), (0, "completed"), done)
        self.assertIn("also cache the result", fx.read(T2))
        self.assertIn("Status: resolved", fx.read(T2))

    def test_a_fresh_approval_of_a_plan_with_a_resolved_ticket_builds_the_rest(self):
        # Promise: approving a plan whose first ticket was already resolved (an earlier session, or by hand) builds
        # the open tickets and finishes; the resolved one is not built again.
        fx = fixture(self)
        fx.repo.resolve(T1, "feat: 01 done in an earlier session")
        done = self.approved(fx, False)
        self.assertEqual((done["exit_code"], done["status"]), (0, "completed"), done)
        self.assertIn("Status: resolved", fx.read(T2))
        self.assertEqual([call["agent"] for call in seen(fx)].count("ticket-builder"), 1)

    def test_control_a_ticket_resolved_by_hand_after_approval_still_stops(self):
        fx = fixture(self)
        session = ("--tickets-per-session", "1")
        digest = self.run_run(fx, "--plan", "plans/f", *session, "--dry-run", ci=False)
        handoff = self.run_run(fx, "--plan", "plans/f", *session, "--approve", digest["approval_digest"], ci=False)
        self.assertEqual(handoff["exit_code"], 15, handoff)
        fx.repo.resolve(T2, "feat: 02 by hand")
        stopped = self.run_run(fx, "--resume", "f", *session, ci=False)
        self.assertEqual(stopped["exit_code"], 12, stopped)
        self.assertIn("02-b is resolved without completion evidence", fx.read(".skywrights/state/result-f.json"))

    def test_cancelling_a_run_ends_its_builder_and_the_run_resumes(self):
        # Promise: stopping `skywrights run` (SIGTERM, or Ctrl-Break on Windows) also ends the builder it started,
        # and the run can be resumed at once. The fake builder writes its pid when it starts, then waits.
        fx = fixture(self, {"builder_sleep": 120})
        real = fx.fake_dir / "real_agent.py"
        real.write_text(SLEEPY.replace(
            'bump(agent)\n', 'bump(agent)\nif agent == "ticket-builder" and scenario.get("builder_sleep"):\n'
            '    (BASE / "builder.pid").write_text(str(os.getpid()))\n', 1), encoding="utf-8")
        digest = self.run_run(fx, "--plan", "plans/f", "--dry-run", ci=False)["approval_digest"]
        windows = sys.platform == "win32"
        parent = subprocess.Popen([sys.executable, "-m", "skywrights", "run", "--launcher", fx.fake(), "--plan", "plans/f",
                                   "--approve", digest], env=fx.env(), cwd=fx.repo.dir, stdin=subprocess.DEVNULL,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                  creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if windows else 0)
        self.addCleanup(lambda: parent.poll() is None and parent.kill())
        marker = fx.fake_dir / "builder.pid"
        for _ in range(600):
            if marker.is_file() and marker.read_text():
                break
            if parent.poll() is not None:
                self.fail("the run ended before its builder started: %s" % (parent.communicate(),))
            time.sleep(0.1)
        builder = int(marker.read_text())
        self.addCleanup(stop_pid, builder)
        self.assertTrue(alive(builder))
        parent.send_signal(signal.CTRL_BREAK_EVENT if windows else signal.SIGTERM)
        out, err = parent.communicate(timeout=60)
        for _ in range(100):
            if not alive(builder):
                break
            time.sleep(0.1)
        self.assertFalse(alive(builder), "the builder outlived the cancelled run")
        result = json.loads(out)
        self.assertEqual((result["exit_code"], result["status"]), (12, "blocked"), out + err)
        fx.scenario(builder_sleep=0)
        marker.unlink()
        done = self.run_run(fx, "--resume", "f", ci=False)
        self.assertEqual((done["exit_code"], done["status"]), (0, "completed"), done)

    def test_a_repair_that_weakens_a_check_late_in_a_long_block_is_refused(self):
        # Promise: a plan repair never relaxes a check. The weakened line sits far from the block's opening fence,
        # so a diff hunk alone does not show it is inside a check block.
        check = "$ %s t.py\nexit 0\nprints ok\n" % sys.executable
        for planner, kept in (("late", "exit 0\nprints ok\n```"), ("exit", "exit 0\nprints ok\n```")):
            with self.subTest(planner=planner):
                fx = fixture(self, {"builder_noop": True, "planner": planner}, max_retries="1")
                text = fx.read(T1).replace("## Done when", "```check\n" + check * 3 + "```\n\n## Done when", 1)
                fx.repo.path(T1).write_text(text, encoding="utf-8")
                fx.repo.commit("01 has a long check block")
                self.assertEqual(self.approved(fx, False)["exit_code"], 12)
                refused = self.run_run(fx, "--resume", "f", "--repair", ci=False)
                self.assertEqual((refused["exit_code"], refused["status"]), (12, "blocked"), refused)
                self.assertIn("REPAIR-REFUSED 01", fx.read(".skywrights/state/progress-f.log"))
                self.assertEqual(fx.read(T1), text)
                self.assertIn(kept, fx.read(T1))
                self.assertFalse(fx.repo.path(".skywrights/state/repair-f.patch").exists())

    def test_a_repair_needs_a_resume_and_a_plan_gap(self):
        fx = Fixture(self)
        self.assertEqual(self.run_run(fx, "--plan", "plans/f", "--repair", ci=True)["exit_code"], 12)
        fx = fixture(self, ASKS)
        self.assertEqual(self.approved(fx, False)["exit_code"], 10)
        refused = self.run_run(fx, "--resume", "f", "--repair", ci=False)
        self.assertEqual(refused["exit_code"], 12)

    def test_a_pause_ends_the_run_with_the_same_code_in_both_modes(self):
        for ci in (False, True):
            with self.subTest(ci=ci):
                fx = Fixture(self, tickets_per_session="1")
                first = self.approved(fx, ci)
                self.assertEqual((first["exit_code"], first["status"]), (15, "paused"))
                final = self.run_run(fx, "--resume", "f", ci=ci)
                self.assertEqual((final["exit_code"], final["status"]), (0, "completed"))

    def test_plan_approval_is_the_digest_in_both_modes(self):
        for ci in (False, True):
            with self.subTest(ci=ci):
                fx = Fixture(self)
                stopped = self.run_run(fx, "--plan", "plans/f", ci=ci)
                self.assertEqual((stopped["exit_code"], stopped["status"]), (10, "approval_required"))
                self.assertEqual(fx.calls(), [])

    def test_a_spawn_stop_is_exit_17_in_both_modes(self):
        for ci in (False, True):
            with self.subTest(ci=ci):
                fx = Fixture(self)
                digest = self.run_run(fx, "--plan", "plans/f", "--launcher", "subagent", "--dry-run", ci=ci)["approval_digest"]
                done = self.run_run(fx, "--plan", "plans/f", "--launcher", "subagent", "--approve", digest, ci=ci)
                self.assertEqual((done["exit_code"], done["status"]), (17, "paused"))


if __name__ == "__main__":
    unittest.main()
