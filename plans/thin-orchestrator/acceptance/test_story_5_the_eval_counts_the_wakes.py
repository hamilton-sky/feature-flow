"""Story 5: `feature-flow eval f` counts the WAKE lines of the progress log."""

import json
import subprocess
import sys
import tempfile
import unittest

from fixture import Fixture, PROGRESS_LOG, ROOT


class EvalWakes(unittest.TestCase):
    def setUp(self):
        self.fx = Fixture(self)
        self.fx.start()  # a run log for the eval to read
        self.home = tempfile.TemporaryDirectory()
        self.addCleanup(self.home.cleanup)

    def eval(self):
        done = subprocess.run([sys.executable, "-m", "feature_flow", "eval", "f", "--claude-home", self.home.name],
                              cwd=str(self.fx.repo.dir), env=self.fx.env(), stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True, timeout=120)
        self.assertEqual(done.returncode, 0, done.stderr[:500])
        return json.loads(self.fx.read("plans/f/eval.json"))

    # - [ ] After a `drive` run that woke the orchestrator twice (an `ask-user` and a `done`),
    #   `feature-flow eval <feature>` writes `plans/<feature>/eval.json` with
    #   `"wakes": {"total": 2, "by_reason": {"ask-user": 1, "done": 1}}`.
    def test_two_wakes_are_counted_by_reason(self):
        log = self.fx.repo.path(PROGRESS_LOG)
        log.write_text(
            "2026-12-13T10:00:00Z PROGRESS f ticket 01 build 0 min\n"
            "2026-12-13T10:03:00Z PROGRESS f ticket 01 build 3 min\n"
            "2026-12-13T10:04:00Z WAKE ask-user: 01-a asks you: which way?\n"
            "2026-12-13T10:30:00Z PROGRESS f ticket 02 review 1 min\n"
            "2026-12-13T10:40:00Z WAKE done: run the eval and report\n", encoding="utf-8")
        record = self.eval()
        self.assertEqual(record.get("wakes"), {"total": 2, "by_reason": {"ask-user": 1, "done": 1}}, sorted(record))

    # - [ ] For a run with no `progress-<feature>.log`, `"wakes"` is `null`.
    def test_a_run_without_a_progress_log_has_null_wakes(self):
        self.assertFalse(self.fx.repo.path(PROGRESS_LOG).exists())
        record = self.eval()
        self.assertIn("wakes", record)
        self.assertIsNone(record["wakes"])


if __name__ == "__main__":
    unittest.main()
