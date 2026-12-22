"""The release gate publishes only a commit whose tests passed on that exact commit, and the README (the PyPI page)
links only to absolute addresses whose files are in this repository."""

import importlib.util
import os
import re
import shutil
import subprocess
import tempfile
import textwrap
import unittest
from pathlib import Path

from helpers import ROOT

spec = importlib.util.spec_from_file_location("release_gate", str(ROOT / ".github" / "scripts" / "release_gate.py"))
release_gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release_gate)

SHA = "a" * 40


def run(status="completed", conclusion="success", sha=SHA, event="push", attempt=1, created="2026-12-15T10:00:00Z",
        id=1):
    return {"head_sha": sha, "event": event, "status": status, "conclusion": conclusion, "run_attempt": attempt,
            "created_at": created, "id": id}


class ReleaseGate(unittest.TestCase):
    def test_a_passed_push_run_at_the_commit_lets_it_release(self):
        self.assertEqual(release_gate.decide([run()], SHA)[0], "pass")

    def test_failed_cancelled_skipped_or_missing_runs_block_it(self):
        for conclusion in ("failure", "cancelled", "skipped", "timed_out", None):
            with self.subTest(conclusion=conclusion):
                self.assertEqual(release_gate.decide([run(conclusion=conclusion)], SHA)[0], "fail")
        self.assertEqual(release_gate.decide([], SHA)[0], "fail")

    def test_another_commit_or_a_pull_request_run_does_not_count(self):
        self.assertEqual(release_gate.decide([run(sha="b" * 40)], SHA)[0], "fail")
        self.assertEqual(release_gate.decide([run(event="pull_request")], SHA)[0], "fail")

    def test_a_run_still_going_is_waited_for(self):
        self.assertEqual(release_gate.decide([run(status="in_progress", conclusion=None)], SHA)[0], "wait")

    def test_the_newest_attempt_decides(self):
        runs = [run(conclusion="failure", attempt=1), run(conclusion="success", attempt=2, id=2)]
        self.assertEqual(release_gate.decide(runs, SHA)[0], "pass")
        runs = [run(conclusion="success", attempt=1), run(conclusion="failure", attempt=2, id=2)]
        self.assertEqual(release_gate.decide(runs, SHA)[0], "fail")

    def test_newest_run_then_attempt_in_either_order(self):
        old = run(attempt=3)
        fresh = run(id=2, created="2026-12-15T11:00:00Z", conclusion="failure")
        for latest, verdict in (([fresh], "fail"), ([dict(fresh, status="queued")], "wait"),
                                ([fresh, dict(fresh, run_attempt=2, conclusion="success")], "pass")):
            for runs in ([old] + latest, latest[::-1] + [old]):
                self.assertEqual(release_gate.decide(runs, SHA)[0], verdict)

    def test_main_waits_then_passes_and_a_lookup_error_fails(self):
        answers = [[run(status="queued", conclusion=None)], [run()]]
        said = []
        rc = release_gate.main(["o/r", SHA, "--wait-minutes", "5"], fetch=lambda repo, sha: answers.pop(0),
                               sleep=lambda s: None, out=said.append)
        self.assertEqual(rc, 0, said)

        def broken(repo, sha):
            raise RuntimeError("HTTP 502")
        self.assertEqual(release_gate.main(["o/r", SHA], fetch=broken, sleep=lambda s: None, out=said.append), 1)
        self.assertIn("HTTP 502", said[-1])

    def test_main_gives_up_when_the_wait_runs_out(self):
        said = []
        rc = release_gate.main(["o/r", SHA, "--wait-minutes", "0"],
                               fetch=lambda repo, sha: [run(status="in_progress", conclusion=None)],
                               sleep=lambda s: None, out=said.append)
        self.assertEqual(rc, 1)
        self.assertIn("gave up", said[-1])

    def test_publish_needs_the_tests_job(self):
        text = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
        self.assertIn("needs: [build, tests]", text)
        self.assertIn("release_gate.py", text)


class WorkflowChanges(unittest.TestCase):
    def test_the_push_run_the_release_gate_waits_for_runs_the_slow_group(self):
        workflow = (ROOT / ".github" / "workflows" / "tests.yml").read_text(encoding="utf-8")
        self.assertIn("SKYWRIGHTS_SLOW_TESTS: ${{ github.event_name != 'pull_request' && '1' || '0' }}", workflow)
        self.assertIn("schedule:", workflow)
        self.assertIn("workflow_dispatch:", workflow)
        self.assertIn("push", release_gate.COUNTED)

    @unittest.skipUnless(os.name != "nt" and shutil.which("bash"), "requires the workflow's Bash shell")
    def test_git_diff_failure_never_reports_a_docs_only_change(self):
        workflow = (ROOT / ".github" / "workflows" / "tests.yml").read_text(encoding="utf-8")
        step = workflow.split("id: diff\n", 1)[1].split("\n\n", 1)[0]
        script = textwrap.dedent(step.split("run: |\n", 1)[1])
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "output"
            env = dict(os.environ, GITHUB_EVENT_NAME="pull_request", GITHUB_OUTPUT=str(output), HEAD="HEAD")
            result = subprocess.run(["bash", "-e", "-c", script], cwd=ROOT,
                                    env=dict(env, BASE="missing-diff-base-for-test"), capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(output.exists())
            result = subprocess.run(["bash", "-e", "-c", script], cwd=ROOT,
                                    env=dict(env, BASE="HEAD"), capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(output.read_text(encoding="utf-8"), "code=false\n")


class ReadmeLinks(unittest.TestCase):
    """PyPI shows the README with no repository around it: a relative link there leads nowhere."""

    LINK = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)\)")
    OURS = re.compile(r"^https://(?:github\.com/hamilton-sky/skywrights/blob/main|"
                      r"raw\.githubusercontent\.com/hamilton-sky/skywrights/main)/([^#?]+)")

    def test_first_run_precedes_advanced_options_and_keeps_the_evidence_visible(self):
        text = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertLess(text.index("## Quick start"), text.index("## Modes"))
        self.assertLess(text.index("## Modes"), text.index("## Extra checks and flow plugins"))
        self.assertIn("/docs/paired-benchmark.md", text)

    def test_every_link_is_absolute_and_each_file_of_ours_exists(self):
        text = (ROOT / "README.md").read_text(encoding="utf-8")
        targets = self.LINK.findall(text)
        self.assertTrue(targets)
        for target in targets:
            with self.subTest(target=target):
                self.assertRegex(target, r"^(https?:|mailto:|#)")
                ours = self.OURS.match(target)
                if ours:
                    self.assertTrue((ROOT / ours.group(1)).exists(), ours.group(1))


if __name__ == "__main__":
    unittest.main()
