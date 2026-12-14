"""`depth <story> lighten|add|remove ...`: the orchestrator changes a story's review depth inside the safety floor."""

import re
import unittest

import test_story_drive as base

SECOND = "=== SECOND REVIEWER ==="
PLAN = [("s1", []), ("s1", []), ("s1", []), ("s2", []), ("s2", []), ("s2", [])]
L3_PLAN = [("s1", []), ("s1", ["Level: 3"]), ("s1", [])] + PLAN[3:]
FLOOR = ("smoke", "quick-check", "floor-guard", "footprint", "full-test", "acceptance", "final-review")


class Depth(unittest.TestCase):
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
               ("s1", "lighten", "ab"), ("s1",), ())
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


if __name__ == "__main__":
    unittest.main()
