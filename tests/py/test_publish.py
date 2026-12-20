"""Exercise draft publication without network calls or GitHub credentials."""
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import subprocess
import sys
import unittest
from unittest.mock import patch

from helpers import ROOT, Repo
import test_run_entry

sys.path.insert(0, str(ROOT))
from feature_flow.commands import publish


class Draft(unittest.TestCase):
    args = SimpleNamespace(repo="example/project", head="changes/labels", base="main",
                           feature="button", revision="a" * 40)
    pr = dict(url="https://example.org/pr/1", isDraft=True, headRefOid=args.revision, isCrossRepository=False,
              headRefName=args.head, baseRefName=args.base)

    def setUp(self):
        base_check = patch.object(publish, "check_base")
        self.addCleanup(base_check.stop)
        self.base_check = base_check.start()

    def test_create_and_retry_are_idempotent(self):
        rows = json.dumps([self.pr])
        with patch.object(publish, "gh", side_effect=[self.args.revision, "[]", "", self.args.revision, rows,
                                                    self.args.revision, rows]) as gh:
            self.assertEqual(publish.draft(self.args), self.pr["url"])
            self.assertEqual(publish.draft(self.args), self.pr["url"])
        creates = [call.args for call in gh.call_args_list if call.args[:2] == ("pr", "create")]
        self.assertEqual(len(creates), 1)
        self.assertIn("--draft", creates[0])

    def test_mismatched_branch_or_pr_never_creates_a_draft(self):
        for override in (dict(isDraft=False), dict(headRefOid="b" * 40), dict(isCrossRepository=True),
                         dict(baseRefName="other"), dict(headRefName="other"), dict(url=""), None):
            replies = [self.args.revision, json.dumps([dict(self.pr, **override)])] if override else ["b" * 40]
            with self.subTest(override=override), patch.object(publish, "gh", side_effect=replies) as gh:
                with self.assertRaises(ValueError):
                    publish.draft(self.args)
                self.assertFalse(any(call.args[:2] == ("pr", "create") for call in gh.call_args_list))


class Branch(unittest.TestCase):
    def test_unreviewed_commits_in_pr_are_rejected(self):
        repo = Repo(local=False)
        self.addCleanup(repo.close)
        repo.path("readme").write_text("original")
        repo.commit("target")
        target = repo.head()
        repo.path("unrelated").write_text("outside approval")
        repo.commit("previous branch change")
        baseline = repo.head()
        repo.path("one").write_text("edited")
        repo.commit("approved scope")
        args = SimpleNamespace(repo="example/project", base="main", baseline=baseline, revision=repo.head(),
                               quick_file=["one"], feature="example")
        previous = Path.cwd()
        self.addCleanup(os.chdir, previous)
        os.chdir(repo.dir)
        with patch.object(publish, "gh", return_value=target), self.assertRaisesRegex(ValueError, "outside"):
            publish.check_base(args)
        with patch.object(publish, "gh", return_value=baseline):
            publish.check_base(args)


class Quick(unittest.TestCase):
    setUp = test_run_entry.Entry.setUp
    invoke = test_run_entry.Entry.invoke

    def test_exact_file_list_and_revision(self):
        base = self.repo.head()
        result = self.invoke("--task", "edit button", "--launcher", "fake:agent.py", mode="--ci")
        cmd = [sys.executable, "-B", "-m", "feature_flow", "publish", result["feature"],
               "--delivery-id", result["delivery_id"], "--attempt", str(result["attempt"]),
               "--revision", self.repo.head(), "--baseline", base, "--quick-file", "ui/button label"]
        for args, code in ((cmd, 0), (cmd[:-1] + ["outside"], 12), (cmd + ["--attempt", "2"], 12)):
            proc = subprocess.run(args, cwd=self.root, env=dict(os.environ, PYTHONPATH=str(ROOT)),
                                  capture_output=True, text=True, timeout=20)
            self.assertEqual(proc.returncode, code, proc.stderr)

    def test_protected_job_requires_producer_exit_and_stdout(self):
        baseline = self.repo.head()
        result = self.invoke("--task", "edit button", "--launcher", "fake:agent.py", mode="--ci")
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "stdout.json"
            command = [sys.executable, "-B", "-m", "feature_flow", "publish", result["feature"],
                       "--delivery-id", result["delivery_id"], "--attempt", str(result["attempt"]),
                       "--revision", self.repo.head(), "--baseline", baseline, "--quick-file", "ui/button label",
                       "--result", str(output)]
            for rc, body, expected in (("0", result, 0), ("12", result, 12), ("0", {}, 12),
                                       ("0", dict(result, scope=["other"]), 12),
                                       ("0", dict(result, verification={"passed": 999}), 12)):
                output.write_text(json.dumps(body), encoding="utf-8")
                done = subprocess.run([*command, "--run-exit", rc], env=dict(os.environ, PYTHONPATH=str(ROOT)),
                                      cwd=self.root, timeout=25, capture_output=True, text=True)
                self.assertEqual(done.returncode, expected, done.stderr)

    def test_echo_is_inconclusive_by_default(self):
        self.config.write_text("Test: echo success\n")
        self.repo.commit("replace the test command")
        result = self.invoke("--task", "edit button", "--launcher", "fake:agent.py", mode="--ci", expected=12)
        self.assertEqual(result["verification"]["inconclusive"], 1)
        self.assertFalse(result["outcome"]["scoped_success"])
