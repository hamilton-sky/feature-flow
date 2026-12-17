"""`depth <story> lighten|add|remove ...`: the orchestrator changes a story's review depth inside the safety floor."""

import re
import unittest

import test_story_drive as base

SECOND = "=== SECOND REVIEWER ==="
PLAN = [("s1", []), ("s1", []), ("s1", []), ("s2", []), ("s2", []), ("s2", [])]
L3_PLAN = [("s1", []), ("s1", ["Level: 3"]), ("s1", [])] + PLAN[3:]
FLOOR = ("smoke", "quick-check", "floor-guard", "footprint", "full-test", "acceptance", "final-review")


class DepthCase(unittest.TestCase):
    def setUp(self):
        self.d = base.StoryDrive("setup")  # the story build's own fixture, used without its tests
        self.addCleanup(self.d.doCleanups)

    def __getattr__(self, name):
        if name == "d":
            raise AttributeError(name)
        return getattr(self.d, name)

    def depth(self, *args):
        return self.flow("depth", *args)

    def log_lines(self, word):
        out = []
        for line in self.repo.log().splitlines():
            parts = line.split(",", 2)
            if len(parts) == 3 and parts[2].split()[:1] == [word]:
                out.append(parts[2])
        return out

    def to_review(self):
        seen = self.drive(until=lambda line: line.startswith("REVIEW"))
        self.assertTrue(seen[-1].startswith("REVIEW plans/f all "), seen)
        return seen[-1]

    def plan(self, depths=("strict", "strict"), plan=PLAN, **env):
        self.d.setup(plan, depths=[("s1", depths[0]), ("s2", depths[1])], **env)


class Depth(DepthCase):
    def test_lighten_logs_and_prints_the_line_and_the_review_is_one_reviewer(self):
        self.plan()
        self.assertEqual(self.depth("s1", "lighten", "two", "clean", "passes"),
                         (0, "DEPTH s1 strict->light two clean passes"))
        self.assertEqual(self.log_lines("DEPTH"), ["DEPTH s1 strict->light two clean passes"])
        line = self.to_review()
        self.assertFalse(line.endswith(" pair"), line)
        self.assertNotIn(SECOND, self.flow("prompt")[1])

    def test_lighten_twice_reaches_lightest(self):
        self.plan()
        self.assertEqual(self.depth("s1", "lighten", "one"), (0, "DEPTH s1 strict->light one"))
        self.assertEqual(self.depth("s1", "lighten", "two"), (0, "DEPTH s1 light->lightest two"))
        self.assertEqual(self.depth("s1", "lighten", "three")[0], 1)
        self.to_review()
        self.assertIn("diff-only review of a story, run no command", self.flow("prompt")[1].lower())

    def test_remove_and_add_walk_the_ladder_and_the_second_story_keeps_its_plan(self):
        self.plan()
        self.assertEqual(self.depth("s1", "remove", "second-reviewer", "r1"), (0, "DEPTH s1 strict->light r1"))
        self.assertEqual(self.depth("s1", "remove", "reviewer-commands", "r2"), (0, "DEPTH s1 light->lightest r2"))
        self.assertEqual(self.depth("s1", "add", "reviewer-commands", "r3"), (0, "DEPTH s1 lightest->light r3"))
        self.assertEqual(self.depth("s1", "add", "second-reviewer", "r4"), (0, "DEPTH s1 light->strict r4"))
        self.assertTrue(self.to_review().endswith(" pair"))

    def test_a_block_already_in_the_wanted_state_is_nothing_to_change(self):
        self.plan()
        rc, out = self.depth("s1", "add", "second-reviewer", "again")
        self.assertEqual(rc, 1, out)
        self.assertTrue(out.startswith("DEPTH-REFUSED s1 strict->strict nothing to change"), out)
        self.assertEqual(self.log_lines("DEPTH"), [])
        self.assertEqual(len(self.log_lines("DEPTH-REFUSED")), 1)

    def test_each_floor_block_is_refused_naming_it_with_no_state_change(self):
        self.plan()
        for name in FLOOR:
            for action in ("remove", "add"):
                with self.subTest(block=name, action=action):
                    rc, out = self.depth("s1", action, name, "to", "save", "time")
                    self.assertEqual(rc, 1, out)
                    self.assertRegex(out, r"^DEPTH-REFUSED s1 strict->strict floor %s: .*to save time"
                                     % re.escape(name))
                    self.assertTrue([l for l in self.log_lines("DEPTH-REFUSED") if "floor %s:" % name in l])
        self.assertEqual(self.log_lines("DEPTH"), [])
        self.assertTrue(self.to_review().endswith(" pair"))

    def test_a_level_3_story_never_goes_to_lightest(self):
        self.plan(plan=L3_PLAN)
        self.assertEqual(self.depth("s1", "lighten", "one"), (0, "DEPTH s1 strict->light one"))
        for args in (("lighten", "more"), ("remove", "reviewer-commands", "more")):
            rc, out = self.depth("s1", *args)
            self.assertEqual(rc, 1, out)
            self.assertRegex(out, r"^DEPTH-REFUSED s1 light->lightest floor level-3-story-light: ")
        self.assertTrue([l for l in self.log_lines("DEPTH-REFUSED") if "floor level-3-story-light" in l])

    def test_a_lightened_level_3_story_is_reviewed_by_one_reviewer(self):
        self.plan(plan=L3_PLAN)
        self.assertEqual(self.depth("s1", "lighten", "one"), (0, "DEPTH s1 strict->light one"))
        self.assertFalse(self.to_review().endswith(" pair"))
        self.assertNotIn(SECOND, self.flow("prompt")[1])

    def test_an_unchanged_level_3_story_planned_light_is_a_pair_and_the_first_change_reads_from_strict(self):
        self.plan(depths=("light", "light"), plan=L3_PLAN)
        self.assertEqual(self.depth("s1", "lighten", "one"), (0, "DEPTH s1 strict->light one"))
        self.assertEqual(self.depth("s1", "add", "second-reviewer", "back"), (0, "DEPTH s1 light->strict back"))
        self.assertTrue(self.to_review().endswith(" pair"))

    def test_a_level_3_story_planned_light_with_no_depth_call_is_a_pair(self):
        self.plan(depths=("light", "light"), plan=L3_PLAN)
        self.assertTrue(self.to_review().endswith(" pair"))

    def test_a_reason_starting_re_tighten_is_refused(self):
        self.plan()
        rc, out = self.depth("s1", "lighten", "re-tighten:", "quick", "check")
        self.assertNotEqual(rc, 0, out)
        self.assertEqual(self.log_lines("DEPTH"), [])

    def test_a_story_planned_none_takes_no_change(self):
        self.plan(depths=("none", "light"))
        for args in (("lighten", "why"), ("remove", "second-reviewer", "why"), ("add", "second-reviewer", "why")):
            rc, out = self.depth("s1", *args)
            self.assertEqual(rc, 1, out)
            self.assertIn("floor final-review: ", out)
        self.assertEqual(self.log_lines("DEPTH"), [])

    def test_the_lock_refuses_a_lightening_and_allows_add(self):
        self.plan(FLOW_DEPTH_LOCK="1")
        for args in (("lighten", "why"), ("remove", "second-reviewer", "why")):
            rc, out = self.depth("s1", *args)
            self.assertEqual(rc, 1, out)
            self.assertRegex(out, r"^DEPTH-REFUSED s1 strict->light floor FLOW_DEPTH_LOCK: ")
        self.assertTrue([l for l in self.log_lines("DEPTH-REFUSED") if "floor FLOW_DEPTH_LOCK" in l])
        self.assertEqual(self.log_lines("DEPTH"), [])

    def test_the_lock_lets_a_light_story_be_made_stricter(self):
        self.plan(depths=("light", "light"), FLOW_DEPTH_LOCK="1")
        self.assertEqual(self.depth("s1", "add", "second-reviewer", "risky"), (0, "DEPTH s1 light->strict risky"))
        self.assertTrue(self.to_review().endswith(" pair"))

    def test_a_missing_reason_an_unknown_story_block_or_action_is_a_usage_error(self):
        self.plan()
        bad = (("s1", "lighten"), ("s1", "remove", "second-reviewer"), ("s1", "add", "second-reviewer"),
               ("nosuch", "lighten", "why"), ("s1", "remove", "nosuchblock", "why"), ("s1", "flip", "why"),
               ("s1", "lighten", "a"), ("s1",), ())
        for args in bad:
            with self.subTest(args=args):
                rc, out = self.depth(*args)
                self.assertNotEqual(rc, 0, out)
                self.assertTrue(out.startswith("STOP ") or rc == 2, out)
        self.assertEqual(self.log_lines("DEPTH"), [])

    def test_a_story_under_review_takes_no_change(self):
        self.plan()
        self.to_review()
        rc, out = self.depth("s1", "lighten", "too late")
        self.assertEqual(rc, 1, out)
        self.assertRegex(out, r"^DEPTH-REFUSED s1 strict->light no effect now: ")
        self.assertEqual(self.log_lines("DEPTH"), [])


FAIL_02 = "FEATURE\n1. major x.py (ticket 02): wrong - fix it\n\nREVIEW: FAIL\n"
ACCEPT = "Acceptance: `%s -c \"import os, sys; assert os.path.exists('w9')\"`\n" % base.PYTHON.strip('"')


class Retighten(DepthCase):
    """Any failure puts a lightened story back to its planned depth, with a `re-tighten: <source>` reason."""

    def lightened(self, **kw):
        self.plan(**kw)
        self.assertEqual(self.depth("s1", "lighten", "passing"), (0, "DEPTH s1 strict->light passing"))

    def retightens(self):
        return [l for l in self.log_lines("DEPTH") if " re-tighten: " in l]

    def build_three(self, second="x.txt"):
        self.flow("next")
        self.finish(1)
        self.advance(2)
        self.finish(2, second)
        if second == "quickbad.txt":
            return self.flow("next")[1]
        self.advance(3)
        self.finish(3)
        return self.flow("next")[1]

    def test_a_failing_quick_check_re_tightens(self):
        self.lightened()
        out = self.build_three("quickbad.txt")
        self.assertTrue(out.startswith("BUILD %s 02 " % self.paths[2]), out)
        self.assertEqual(self.retightens(), ["DEPTH s1 light->strict re-tighten: quick check"])

    def test_a_failing_quick_check_of_a_ticket_built_alone_re_tightens(self):
        self.lightened()
        self.build_three("quickbad.txt")
        self.assertEqual(self.depth("s1", "lighten", "again"), (0, "DEPTH s1 strict->light again"))
        self.finish(2, "quickbad.txt")
        self.assertTrue(self.flow("next")[1].startswith("BUILD %s 02 " % self.paths[2]))
        self.assertEqual(self.retightens(), ["DEPTH s1 light->strict re-tighten: quick check"] * 2)

    def test_a_footprint_failure_is_not_a_quick_check_failure_and_does_not_re_tighten(self):
        self.lightened()
        self.flow("next")
        self.finish(1)
        self.advance(2)
        self.finish(2, hook=lambda num, built: self.repo.path("outside.txt").write_text("x\n", encoding="utf-8"))
        self.flow("next")
        self.assertIn("FOOTPRINT-FAIL", self.repo.log())
        self.assertEqual(self.retightens(), [])

    def test_a_red_story_end_full_run_re_tightens(self):
        self.lightened()
        out = self.build_three("bad.txt")
        self.assertTrue(out.startswith("BUILD %s 02 " % self.paths[2]), out)
        self.assertEqual(self.retightens(), ["DEPTH s1 light->strict re-tighten: full run"])

    def test_a_failing_story_review_re_tightens_and_the_rebuilt_story_is_a_pair(self):
        self.lightened()
        self.assertFalse(self.to_review().endswith(" pair"))
        self.reply.write_text(FAIL_02, encoding="utf-8")
        self.assertEqual(self.flow("verdict", str(self.reply)), (0, "OK"))
        out = self.flow("next")[1]
        self.assertTrue(out.startswith("BUILD %s 02 " % self.paths[2]), out)
        self.assertEqual(self.retightens(), ["DEPTH s1 light->strict re-tighten: story review"])
        self.finish(2)
        self.advance(3)
        self.finish(3)
        self.assertTrue(self.flow("next")[1].endswith(" pair"))

    def test_a_failing_final_acceptance_re_tightens_every_lightened_story(self):
        self.lightened(extra=ACCEPT)
        self.assertEqual(self.depth("s2", "lighten", "also"), (0, "DEPTH s2 strict->light also"))

        self.repo.path("plans/f/spec.md").write_text("# Spec\n\n## Stories\n\n- [ ] x\n", encoding="utf-8")
        self.repo.commit("spec")
        self.assertTrue(self.flow("next")[1].startswith("TEST plans/f "))
        self.repo.path("plans/f/acceptance").mkdir(parents=True, exist_ok=True)
        self.repo.path("plans/f/acceptance/check.py").write_text("pass\n", encoding="utf-8")
        self.repo.commit("test(f): acceptance tests")
        self.drive(until=lambda line: "ACCEPT-FAIL" in self.repo.log())
        self.assertEqual(self.retightens(), ["DEPTH s1 light->strict re-tighten: acceptance",
                                             "DEPTH s2 light->strict re-tighten: acceptance"])

    def test_a_story_that_was_not_lightened_logs_no_depth_when_it_fails(self):
        self.plan()
        out = self.build_three("bad.txt")
        self.assertTrue(out.startswith("BUILD "), out)
        self.assertEqual(self.log_lines("DEPTH"), [])

    def test_a_re_tighten_goes_to_the_planned_depth_not_to_strict(self):
        self.plan(depths=("light", "light"))
        self.assertEqual(self.depth("s1", "lighten", "one"), (0, "DEPTH s1 light->lightest one"))
        self.build_three("bad.txt")
        self.assertEqual(self.retightens(), ["DEPTH s1 lightest->light re-tighten: full run"])


if __name__ == "__main__":
    unittest.main()
