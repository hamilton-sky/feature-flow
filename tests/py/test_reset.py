"""`flow.py <feature> reset [NN]`, `feature-flow reset`, and the did-you-mean hints on a typo."""

import io
import json
import os
import subprocess
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout

from helpers import ROOT, Repo

sys.path.insert(0, str(ROOT))
from feature_flow import cli, command  # noqa: E402
from feature_flow.conductor.policy import engineering  # noqa: E402

T1 = "plans/f/tasks/01-a.md"
T2 = "plans/f/tasks/02-b.md"


class Reset(unittest.TestCase):
    def setUp(self):
        self.repo = Repo()

    def tearDown(self):
        self.repo.close()

    def test_reset_clears_the_run_and_reopens_a_claimed_ticket(self):
        baseline = self.repo.head()
        rc, out = self.repo.flow("start")
        token = out.split()[1]
        self.repo.flow("next", FLOW_SESSION=token)
        self.repo.set_status(T1, "claimed")
        self.repo.commit("claim 01")
        rc, out = self.repo.flow("reset", FLOW_TAKEOVER="1")
        self.assertEqual(rc, 0, out)
        self.assertIn("reopened 01-a", out)
        self.assertIn("Status: open", self.repo.path(T1).read_text(encoding="utf-8"))
        saved = self.repo.state()
        self.assertEqual(saved["completion_base"], baseline)
        self.assertFalse({"owner", "phase", "ticket"} & saved.keys())
        self.assertEqual(self.repo.porcelain(), "")
        self.assertEqual(self.repo.git("log", "-1", "--format=%s"), "chore(f): reset 01 to open")
        rc, out = self.repo.flow("start")
        self.assertEqual(rc, 0)
        rc, out = self.repo.flow("next", FLOW_SESSION=out.split()[1])
        self.assertEqual((rc, out), (0, "BUILD %s 01 %s" % (T1, self.repo.head())))

    def test_reset_of_a_named_ticket_reopens_it_even_when_resolved(self):
        self.repo.resolve(T1)
        rc, out = self.repo.flow("reset", "01")
        self.assertEqual(rc, 0, out)
        self.assertIn("Status: open", self.repo.path(T1).read_text(encoding="utf-8"))
        self.assertEqual(self.repo.porcelain(), "")

    def test_reset_while_a_session_owns_the_feature_needs_takeover(self):
        self.repo.flow("start")
        rc, out = self.repo.flow("reset")
        self.assertEqual(rc, 1)
        self.assertIn("FLOW_TAKEOVER=1", out)
        self.assertTrue(self.repo.path(".feature-flow/state/flow-f.state").exists())

    def test_reset_of_an_unknown_ticket_changes_nothing(self):
        self.repo.flow("start")
        rc, out = self.repo.flow("reset", "07", FLOW_TAKEOVER="1")
        self.assertEqual(rc, 1)
        self.assertIn("no ticket 07", out)
        self.assertTrue(self.repo.path(".feature-flow/state/flow-f.state").exists())

    def test_selected_dirty_ticket_refused_before_any_reopen(self):
        repo = self.repo
        for path in (T1, T2):
            repo.set_status(path, "claimed")
        repo.commit("claims")
        head = repo.head()
        original = repo.path(T2).read_text(encoding="utf-8")
        for stage in ("unstaged", "staged", "both"):
            with self.subTest(stage=stage):
                repo.path(T2).write_text(original + stage, encoding="utf-8")
                if stage != "unstaged":
                    repo.git("add", "--", T2)
                if stage == "both":
                    repo.path(T2).write_text(original + "separate change", encoding="utf-8")
                def snapshot():
                    return repo.git("show", ":" + T2), repo.path(T2).read_bytes(), repo.porcelain()
                before = snapshot()
                code, message = repo.flow("reset")
                self.assertEqual(code, 1, message)
                self.assertIn("uncommitted", message)
                self.assertEqual(repo.head(), head)
                self.assertEqual(snapshot(), before)
                self.assertIn("Status: claimed", repo.path(T1).read_text())

    def test_reset_commits_only_the_ticket(self):
        self.repo.set_status(T1, "claimed")
        self.repo.commit("claim")
        self.repo.path("mine.txt").write_text("x\n", encoding="utf-8")
        self.repo.git("add", "mine.txt")
        rc, out = self.repo.flow("reset")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.repo.porcelain(), "A  mine.txt")

    def test_reset_refuses_tickets_with_git_index_flags_that_hide_edits(self):
        self.repo.set_status(T1, "claimed")
        self.repo.commit("claim")
        path = self.repo.path(T1)
        head = self.repo.head()
        original = path.read_text(encoding="utf-8")
        for flag in ("assume-unchanged", "skip-worktree"):
            with self.subTest(flag=flag):
                self.repo.git("update-index", "--" + flag, "--", T1)
                expected = original + "\nPrivate working notes\n"
                path.write_text(expected, encoding="utf-8")
                before = self.repo.git("ls-files", "-v", "--", T1)
                self.assertEqual(self.repo.porcelain(), "")
                rc, out = self.repo.flow("reset", "01")
                self.assertEqual(rc, 1, out)
                self.assertIn(flag, out)
                self.assertEqual(self.repo.head(), head)
                self.assertEqual(path.read_text(encoding="utf-8"), expected)
                self.assertEqual(self.repo.git("ls-files", "-v", "--", T1), before)
                self.repo.git("update-index", "--no-" + flag, "--", T1)
                path.write_text(original, encoding="utf-8")

    def test_reset_preserves_the_approved_gate_and_plan(self):
        self.repo.resolve(T1)
        self.repo.resolve(T2)
        approved = self.repo.head()
        plan = self.repo.path("plans/f")
        bindings = {
            "approved_inputs": engineering.plan_key(plan),
            "approved_acceptance": engineering.acceptance_key(plan),
            "approved_gate_every": "1",
        }
        path = self.repo.path(".feature-flow/state/flow-f.state")
        path.parent.mkdir(parents=True)
        state = dict(bindings, completion_base=approved)
        state.update({"ticket_pass.01": approved, "ticket_pass.02": approved})
        path.write_text("".join(f"{k}={v}\n" for k, v in state.items()), encoding="utf-8")

        self.assertEqual(self.repo.flow("reset")[0], 0)
        self.assertEqual({k: self.repo.state().get(k) for k in bindings}, bindings)
        rc, out = self.repo.flow("next", FLOW_GATE="off")
        self.assertEqual(rc, 1, out)
        self.assertIn("An approved run requires its gate", out)

    def test_reset_preserves_mandatory_engineering_decisions(self):
        pending = [{"action": "block", "summary": "Need runtime access", "reason": "Required for checks",
                    "evidence": "Connection failed", "phase": "implementation"}]
        path = self.repo.path(".feature-flow/state/flow-f.state")
        path.parent.mkdir(parents=True)
        for key, value, message in ((engineering.KEY, json.dumps(pending), engineering.BLOCKED),
                                    ("engineering_error", "1", engineering.INVALID)):
            with self.subTest(key=key):
                path.write_text(f"{key}={value}\n", encoding="utf-8")
                self.assertEqual(self.repo.flow("reset")[0], 0)
                rc, out = self.repo.flow("next")
                self.assertEqual(rc, 1, out)
                self.assertIn(message, out)

    def test_reset_preserves_other_features_and_recovery_patches(self):
        folder = self.repo.path(".feature-flow/state")
        folder.mkdir(parents=True, exist_ok=True)
        names = ["edit-f-login-01.patch", "prompt-f-login-1.md", "edit-f-01.patch",
                 "ask-f-L1.answer", "scout-f-plan-1.txt", "prompt-f-L1-1.md"]
        (folder / "ask-f.why").write_text("stale")
        for name in names + ["prompt-f-1.md"]:
            (folder / name).write_text("keep")
        self.assertEqual(self.repo.flow("reset")[0], 0)
        self.assertFalse((folder / "prompt-f-1.md").exists())
        self.assertFalse((folder / "ask-f.why").exists())
        for name in names:
            self.assertEqual((folder / name).read_text(), "keep")

    def test_failed_reset_can_retry_without_stale_index(self):
        self.repo.resolve(T1)
        hook = self.repo.path(".git/hooks/pre-commit")
        hook.write_bytes(b"#!/bin/sh\nexit 1\n")
        hook.chmod(0o755)
        self.assertNotEqual(self.repo.flow("reset", "01")[0], 0)
        self.assertEqual(self.repo.porcelain(), "")
        hook.unlink()
        self.assertEqual(self.repo.flow("reset", "01")[0], 0)
        self.assertIn("Status: open", self.repo.git("show", "HEAD:" + T1))

    def test_reset_with_nothing_to_do_says_so(self):
        rc, out = self.repo.flow("reset")
        self.assertEqual((rc, out), (0, "OK nothing to reset for f. run /feature-flow f"))


class Typos(unittest.TestCase):
    def run_cli(self, fn, args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            rc = fn(args)
        return rc, out.getvalue(), err.getvalue()

    def test_flow_suggests_the_closest_command(self):
        rc, _, err = self.run_cli(cli.main, ["f", "nxet"])
        self.assertEqual(rc, 2)
        self.assertIn("did you mean: next?", err)

    def test_flow_spots_the_feature_and_command_swapped(self):
        rc, _, err = self.run_cli(cli.main, ["next", "f"])
        self.assertEqual(rc, 2)
        self.assertIn("did you mean: flow.py f next?", err)

    def test_feature_flow_suggests_the_closest_command(self):
        rc, _, err = self.run_cli(command.main, ["stauts", "f"])
        self.assertEqual(rc, 2)
        self.assertIn("did you mean: status?", err)

    def run_module(self, repo, *args):
        env = {k: v for k, v in os.environ.items() if not k.startswith("FLOW_")}
        env["PYTHONPATH"] = str(ROOT)
        return subprocess.run([sys.executable, "-m", "feature_flow"] + list(args), cwd=str(repo.dir),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, env=env)

    def test_status_suggests_the_closest_feature(self):
        repo = Repo()
        try:
            result = self.run_module(repo, "status", "ff")
        finally:
            repo.close()
        self.assertEqual(result.returncode, 2)
        self.assertIn("no ticket folder: plans/ff/tasks", result.stderr)
        self.assertIn("did you mean: f?", result.stderr)

    def test_feature_flow_reset_runs_in_the_current_repo(self):
        repo = Repo()
        try:
            repo.set_status(T1, "in-progress")
            repo.commit("claim")
            result = self.run_module(repo, "reset", "f")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("reopened 01-a", result.stdout)
        finally:
            repo.close()


if __name__ == "__main__":
    unittest.main()
