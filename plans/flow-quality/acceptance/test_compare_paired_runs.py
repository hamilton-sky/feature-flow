"""Exercise only offline public benchmark inputs. No credentials or real providers."""

import itertools
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
RUNNER = ROOT / "benchmarks/paired.py"


class PairedRuns(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name)
        self.calls = home / "unexpected-calls"
        self.output = home / "results.json"
        self.env = {
            "HOME": str(home), "PATH": str(home) + os.pathsep + os.defpath,
            "CALLS": str(self.calls), "PYTHONDONTWRITEBYTECODE": "1",
        }
        for provider in ("claude", "codex"):
            if os.name == "nt":
                (home / (provider + ".cmd")).write_text('@echo invoked>>"%CALLS%"\n@exit /b 1\n')
            else:
                fake = home / provider
                fake.write_text('#!/bin/sh\necho invoked >> "$CALLS"\nexit 1\n')
                fake.chmod(0o755)

    def invoke(self, *args):
        self.assertTrue(RUNNER.is_file(), "missing benchmarks/paired.py")
        result = subprocess.run(
            [sys.executable, RUNNER, *args], cwd=ROOT, env=self.env,
            capture_output=True, text=True, timeout=30,
        )
        self.assertFalse(self.calls.exists(), "an offline request started a provider")
        return result

    def matrix(self, result):
        self.assertEqual(result.returncode, 0, result.stderr)
        try:
            data = json.loads(result.stdout)
        except ValueError as error:
            self.fail(f"expected one JSON document: {error}")
        self.assertIsInstance(data, dict)
        trials = data.get("trials")
        self.assertIsInstance(trials, list)
        self.assertEqual(len(trials), 8)
        cells = {}
        for trial in trials:
            self.assertTrue({"task", "engine", "condition", "fixture_digest"} <= trial.keys())
            task = trial["task"]
            self.assertTrue(task)
            self.assertTrue(trial["fixture_digest"])
            cells[task, trial["engine"], trial["condition"]] = trial["fixture_digest"]
        tasks = {task for task, _, _ in cells}
        self.assertEqual(len(tasks), 2)
        self.assertEqual(set(cells), set(itertools.product(tasks, ("claude", "codex"), ("direct", "flow"))))
        for task in tasks:
            self.assertEqual(len({digest for (name, _, _), digest in cells.items() if name == task}), 1)
        return cells

    # An offline dry run shows exactly eight distinct trials. Each task uses the same starting files, task text and scope across two engines and two conditions. The scoring checks remain outside each disposable Git repository.
    def test_dry_run_reproduces_eight_distinct_cells_with_common_fixtures(self):
        cells = self.matrix(self.invoke("--dry-run"))
        self.assertEqual(self.matrix(self.invoke("--dry-run")), cells)

    # Running without the paid opt-in or requesting a dry run never starts a provider. Offline tests can reproduce the matrix and exercise usage, failures and hidden scoring with synthetic data.
    def test_no_opt_in_never_starts_a_provider(self):
        result = self.invoke()
        if "usage" not in (result.stdout + result.stderr).lower():
            self.matrix(result)
        self.invoke("--output", self.output)
        self.invoke("--dry-run", "--output", self.output)
