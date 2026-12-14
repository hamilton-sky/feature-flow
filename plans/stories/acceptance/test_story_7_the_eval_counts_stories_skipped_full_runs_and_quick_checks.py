"""Story 7: `feature-flow eval` counts stories, skipped full runs and quick checks."""

import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

from story_support import ROOT, Repo

sys.path.insert(0, str(ROOT))
from feature_flow.commands import evaluate  # the package under test, from this checkout
from feature_flow.infra import state

BASE = """2026-10-23T10:00:00Z,-,START
2026-10-23T10:00:10Z,01,BUILD
2026-10-23T10:01:00Z,01,LEVEL-2
2026-10-23T10:02:00Z,01,REVIEW
2026-10-23T10:04:00Z,01,VERDICT-PASS
"""
STORY_LINES = """2026-10-23T10:05:00Z,01,GATE-QUICK
2026-10-23T10:05:10Z,02,GATE-QUICK
2026-10-23T10:05:20Z,03,GATE-QUICK
2026-10-23T10:05:30Z,03,GATE-QUICK
2026-10-23T10:06:00Z,all,GATE-SKIP-UNCHANGED 0123456789ab
2026-10-23T10:06:10Z,all,GATE-SKIP-UNCHANGED 0123456789ab
2026-10-23T10:07:00Z,03,STORY-DONE s1 light
2026-10-23T10:08:00Z,06,STORY-DONE s2 strict
2026-10-23T10:09:00Z,06,STORY-DONE s3 none
"""


class Story7Eval(unittest.TestCase):
    def run_eval(self, log):
        repo = Repo(tickets=())
        self.addCleanup(repo.close)
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        here = os.getcwd()
        os.chdir(str(repo.dir))
        self.addCleanup(os.chdir, here)
        (state.state_dir(repo.dir) / "flow-f.log").write_text(log, encoding="utf-8")
        (state.state_dir(repo.dir) / "flow-f.state").write_text("spent=60\n", encoding="utf-8")
        out, err = io.StringIO(), io.StringIO()
        code = evaluate.main(["f", "--claude-home", home.name], out, err)
        self.assertEqual(code, 0, err.getvalue())
        record = json.loads((repo.dir / "plans" / "f" / "eval.json").read_text(encoding="utf-8"))
        return record["totals"], out.getvalue()

    # `eval.json`'s `totals` has `stories` (the `STORY-DONE` events), `full_runs_skipped` (the
    # `GATE-SKIP-UNCHANGED` events) and `quick_checks` (the `GATE-QUICK` events), each a whole number, 0 for a run
    # without them.
    def test_totals_count_the_three_events(self):
        totals, _ = self.run_eval(BASE + STORY_LINES)
        self.assertEqual((totals.get("stories"), totals.get("full_runs_skipped"), totals.get("quick_checks")),
                         (3, 2, 4))

    def test_a_run_without_them_has_zeros(self):
        totals, _ = self.run_eval(BASE)
        self.assertEqual((totals.get("stories"), totals.get("full_runs_skipped"), totals.get("quick_checks")),
                         (0, 0, 0))
        for key in ("stories", "full_runs_skipped", "quick_checks"):
            self.assertIs(type(totals.get(key)), int)

    # The eval's text summary has one more line with the three counts when any is above 0.
    def test_the_summary_has_one_more_line_with_the_three_counts_when_any_is_above_0(self):
        _, plain = self.run_eval(BASE)
        _, with_counts = self.run_eval(BASE + STORY_LINES)
        extra = [line for line in with_counts.splitlines() if line not in plain.splitlines()]
        counted = [line for line in extra if all(str(n) in line for n in (3, 2, 4))]
        self.assertEqual(len(with_counts.splitlines()), len(plain.splitlines()) + 1, with_counts)
        self.assertEqual(len(counted), 1, extra)

    def test_the_summary_has_no_such_line_when_all_three_are_0(self):
        totals, plain = self.run_eval(BASE)
        self.assertEqual(totals.get("stories"), 0)  # the counts exist, and the line does not
        self.assertNotRegex(plain.lower(), r"quick")


if __name__ == "__main__":
    unittest.main()
