"""Story 5: any failure puts a lightened story back to its planned depth, and the eval shows what was done."""

import io
import json
import os
import re
import sys
import tempfile
import unittest

from _story_case import FAIL_02, PASS, ROOT, SECOND, StoryCase

sys.path.insert(0, str(ROOT / "tests" / "py"))
sys.path.insert(0, str(ROOT))

PLAN = [("s1", []), ("s1", []), ("s1", []), ("s2", []), ("s2", []), ("s2", [])]


class AFailingLightenedStoryIsTightenedAgain(StoryCase):
    def lightened(self, planned="strict", **env):
        self.setup(PLAN, depths=[("s1", planned), ("s2", planned)], **env)
        self.assertEqual(self.depth("s1", "lighten", "passing"), (0, "DEPTH s1 %s->light passing" % planned))

    def retightens(self):
        return [l for l in self.log_lines("DEPTH") if " re-tighten: " in l]

    # After a story at `strict` was lightened, any of these puts it back to `strict` and logs
    # `DEPTH <story> <from>-><to> re-tighten: <source>`: its quick check failing ...
    def test_a_failing_quick_check_puts_a_lightened_story_back_to_strict(self):
        self.lightened()
        self.flow("next")
        self.finish(1)
        self.finish(2, "quickbad.txt")
        self.finish(3)
        rc, out = self.flow("next")
        self.assertTrue(out.startswith("BUILD %s 02 " % self.paths[2]), out)
        found = self.retightens()
        self.assertEqual(len(found), 1, self.repo.log())
        self.assertRegex(found[0], r"^DEPTH s1 light->strict re-tighten: \S")
        self.repo.path("w2/quickbad.txt").unlink()
        self.finish(2)
        rc, out = self.flow("next")
        self.assertTrue(out.startswith("REVIEW plans/f all ") and out.endswith(" pair"), out)

    # ... its story-end full run failing ...
    def test_a_failing_story_end_full_run_puts_a_lightened_story_back_to_strict(self):
        self.lightened()
        self.flow("next")
        self.finish(1)
        self.finish(2, "bad.txt")
        self.finish(3)
        rc, out = self.flow("next")
        self.assertTrue(out.startswith("BUILD %s 02 " % self.paths[2]), out)
        found = self.retightens()
        self.assertEqual(len(found), 1, self.repo.log())
        self.assertRegex(found[0], r"^DEPTH s1 light->strict re-tighten: \S")

    # ... its story review failing ...
    def test_a_failing_story_review_puts_a_lightened_story_back_to_strict(self):
        self.lightened()
        self.assertFalse(self.to_review().endswith(" pair"))
        self.answer(FAIL_02)
        rc, out = self.flow("next")
        self.assertTrue(out.startswith("BUILD %s 02 " % self.paths[2]), out)
        found = self.retightens()
        self.assertEqual(len(found), 1, self.repo.log())
        self.assertRegex(found[0], r"^DEPTH s1 light->strict re-tighten: \S")
        self.finish(2)
        self.finish(3)
        rc, out = self.flow("next")
        self.assertTrue(out.startswith("REVIEW plans/f all ") and out.endswith(" pair"), out)

    # Edge case: two depth changes on one story: each logged; `from` is the depth in force, re-tighten goes to the
    # planned depth.
    def test_a_re_tighten_goes_to_the_planned_depth_not_to_strict(self):
        self.setup(PLAN, depths=[("s1", "light"), ("s2", "light")])
        self.assertEqual(self.depth("s1", "lighten", "one"), (0, "DEPTH s1 light->lightest one"))
        self.to_review()
        self.answer(FAIL_02)
        self.flow("next")
        found = self.retightens()
        self.assertEqual(len(found), 1, self.repo.log())
        self.assertRegex(found[0], r"^DEPTH s1 lightest->light re-tighten: \S")
        self.finish(2)
        self.finish(3)
        rc, out = self.flow("next")
        self.assertTrue(out.startswith("REVIEW plans/f all "), out)
        self.assertFalse(out.endswith(" pair"), out)

    # A story that was never lightened is not re-tightened by a failure.
    def test_a_story_that_was_not_lightened_logs_no_re_tighten_when_it_fails(self):
        self.setup(PLAN, depths=[("s1", "strict"), ("s2", "strict")])
        self.assertEqual(self.depth("s2", "lighten", "other story"), (0, "DEPTH s2 strict->light other story"))
        self.to_review()
        self.answer(FAIL_02 + "\n%s\n\n" % SECOND + PASS)
        self.flow("next")
        self.assertEqual(self.retightens(), [])
        self.assertEqual(self.log_lines("DEPTH"), ["DEPTH s2 strict->light other story"])


LOG = """2026-10-23T10:00:00Z,-,START
2026-10-23T10:00:10Z,01,BUILD
2026-10-23T10:01:00Z,01,GUARD-FAIL
2026-10-23T10:02:00Z,01,BUILD
2026-10-23T10:03:00Z,01,REVIEW
2026-10-23T10:04:00Z,01,VERDICT-PASS
2026-10-23T10:05:00Z,02,BUILD
2026-10-23T10:08:00Z,02,GATE-FAIL
2026-10-23T10:09:00Z,-,HANDOFF
"""
DEPTH_LOG = LOG.replace("2026-10-23T10:05:00Z,02,BUILD\n", (
    "2026-10-23T10:04:30Z,-,DEPTH s1 strict->light two clean passes\n"
    "2026-10-23T10:04:40Z,01,STORY-LEVEL3 s1 02\n"
    "2026-10-23T10:04:50Z,-,DEPTH s1 light->strict re-tighten: quick check\n"
    "2026-10-23T10:05:00Z,02,BUILD\n"))


class TheEvalShowsWhatTheOrchestratorDid(unittest.TestCase):
    def setUp(self):
        import helpers
        from feature_flow.infra import state

        self.repo = helpers.Repo(local=False)
        self.cwd = os.getcwd()
        os.chdir(str(self.repo.dir))
        self.home = tempfile.TemporaryDirectory()
        self.folder = state.state_dir(self.repo.dir)
        (self.folder / "flow-f.state").write_text("spent=725\n", encoding="utf-8")

    def tearDown(self):
        os.chdir(self.cwd)
        self.home.cleanup()
        self.repo.close()

    def evaluate(self, log):
        from feature_flow.commands import evaluate

        (self.folder / "flow-f.log").write_text(log, encoding="utf-8")
        out, err = io.StringIO(), io.StringIO()
        code = evaluate.main(["f", "--claude-home", self.home.name], out, err)
        self.assertEqual(code, 0, err.getvalue())
        record = json.loads((self.repo.dir / "plans" / "f" / "eval.json").read_text(encoding="utf-8"))
        return record["totals"], out.getvalue()

    # `eval.json` has `depth_changes` (a list of `{story, from, to, reason}`, in log order, re-tightens included),
    # `depth_retightens` and `level3_stories` (stories reviewed with a level 3 ticket) in its `totals`; the eval's
    # text summary line shows them.
    def test_the_totals_list_the_depth_changes_in_log_order_and_count_the_re_tightens_and_level_3_stories(self):
        totals, out = self.evaluate(DEPTH_LOG)
        self.assertIn("depth_changes", totals)
        self.assertEqual(totals["depth_changes"], [
            {"story": "s1", "from": "strict", "to": "light", "reason": "two clean passes"},
            {"story": "s1", "from": "light", "to": "strict", "reason": "re-tighten: quick check"}])
        self.assertEqual(totals["depth_retightens"], 1)
        self.assertEqual(totals["level3_stories"], 1)

    def test_the_text_summary_shows_the_depth_counts(self):
        totals, out = self.evaluate(DEPTH_LOG)
        self.assertRegex(out, r"(?i)depth")
        self.assertRegex(out, r"(?i)re-?tighten")
        self.assertRegex(out, r"(?i)level.?3")

    # A run with no depth change has an empty `depth_changes` and zeros, and its other totals are unchanged.
    def test_a_run_without_a_depth_change_has_an_empty_list_zeros_and_the_same_other_totals(self):
        totals, out = self.evaluate(LOG)
        self.assertIn("depth_changes", totals)
        self.assertEqual(totals["depth_changes"], [])
        self.assertEqual((totals["depth_retightens"], totals["level3_stories"]), (0, 0))
        with_depth, _ = self.evaluate(DEPTH_LOG)
        for key in ("tickets", "builds", "reviews", "catches", "reworked", "catches_by_check"):
            self.assertEqual(with_depth[key], totals[key], key)


if __name__ == "__main__":
    unittest.main()
