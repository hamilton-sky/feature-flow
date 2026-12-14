"""Story 4: `depth` adds, removes or lightens a story's review blocks inside a safety floor, and logs each change."""

import re
import sys
import unittest

from _story_case import PASS, ROOT, SECOND, StoryCase, ticket

sys.path.insert(0, str(ROOT / "tests" / "py"))

PLAN = [("s1", []), ("s1", []), ("s1", []), ("s2", []), ("s2", []), ("s2", [])]
L3_PLAN = [("s1", []), ("s1", ["Level: 3"]), ("s1", []), ("s2", []), ("s2", []), ("s2", [])]
FLOOR = ("smoke", "quick-check", "floor-guard", "footprint", "full-test", "acceptance", "final-review")
LIGHTEST_NOTE = "diff-only review of a story, run no command"


class TheOrchestratorChangesDepthInsideTheFloor(StoryCase):
    # `depth <story> lighten <reason...>` moves a story one step down `strict` -> `light` -> `lightest` ... each
    # prints one `DEPTH <story> <from>-><to> <reason>` line, and the story's review runs at the new depth.
    def test_lighten_moves_a_strict_story_to_light_and_its_review_is_one_reviewer(self):
        self.setup(PLAN, depths=[("s1", "strict"), ("s2", "strict")])
        rc, out = self.depth("s1", "lighten", "two", "clean", "passes")
        self.assertEqual((rc, out), (0, "DEPTH s1 strict->light two clean passes"))
        self.assertIn("DEPTH s1 strict->light two clean passes", self.log_lines("DEPTH"))
        line = self.to_review()
        self.assertFalse(line.endswith(" pair"), line)
        self.assertNotIn(SECOND, self.flow("prompt")[1])

    def test_lighten_twice_reaches_lightest_logs_each_change_and_the_review_reads_the_diff_only(self):
        self.setup(PLAN, depths=[("s1", "strict"), ("s2", "strict")])
        self.assertEqual(self.depth("s1", "lighten", "first reason"), (0, "DEPTH s1 strict->light first reason"))
        self.assertEqual(self.depth("s1", "lighten", "second reason"), (0, "DEPTH s1 light->lightest second reason"))
        self.assertEqual(self.log_lines("DEPTH"), ["DEPTH s1 strict->light first reason",
                                                   "DEPTH s1 light->lightest second reason"])
        self.to_review()
        self.assertIn(LIGHTEST_NOTE, self.flow("prompt")[1].lower())

    # `depth <story> remove second-reviewer <reason...>` is `strict` -> `light`, `remove reviewer-commands` is
    # `light` -> `lightest`, and `add <block> <reason...>` goes back up.
    def test_remove_and_add_walk_the_ladder_by_block(self):
        self.setup(PLAN, depths=[("s1", "strict"), ("s2", "strict")])
        self.assertEqual(self.depth("s1", "remove", "second-reviewer", "r1"), (0, "DEPTH s1 strict->light r1"))
        self.assertEqual(self.depth("s1", "remove", "reviewer-commands", "r2"), (0, "DEPTH s1 light->lightest r2"))
        self.assertEqual(self.depth("s1", "add", "reviewer-commands", "r3"), (0, "DEPTH s1 lightest->light r3"))
        self.assertEqual(self.depth("s1", "add", "second-reviewer", "r4"), (0, "DEPTH s1 light->strict r4"))
        line = self.to_review()
        self.assertTrue(line.endswith(" pair"), line)

    def test_add_raises_a_story_planned_light_to_a_pair(self):
        self.setup(PLAN, depths=[("s1", "light"), ("s2", "light")])
        self.assertEqual(self.depth("s1", "add", "second-reviewer", "risky"), (0, "DEPTH s1 light->strict risky"))
        self.assertTrue(self.to_review().endswith(" pair"))

    # A change that would go below the safety floor is refused (exit 1, a `DEPTH-REFUSED` line, nothing changes),
    # and the refusal line and the log name the floor it would break. The floor: `smoke`, `quick-check`,
    # `floor-guard`, `footprint`, `full-test`, `acceptance`, `final-review`.
    def test_every_floor_block_is_refused_naming_the_floor_and_nothing_changes(self):
        self.setup(PLAN, depths=[("s1", "strict"), ("s2", "strict")])
        for name in FLOOR:
            with self.subTest(block=name):
                rc, out = self.depth("s1", "remove", name, "to", "save", "time")
                self.assertEqual(rc, 1, out)
                self.assertRegex(out, r"^DEPTH-REFUSED s1 \S+->\S+ floor %s: .*to save time" % re.escape(name))
                self.assertTrue([l for l in self.log_lines("DEPTH-REFUSED") if "floor %s" % name in l], self.repo.log())
        self.assertEqual(self.log_lines("DEPTH"), [])
        self.assertTrue(self.to_review().endswith(" pair"))

    # ... a story with a level 3 ticket never goes below `light`
    def test_a_story_with_a_level_3_ticket_never_goes_below_light(self):
        self.setup(L3_PLAN, depths=[("s1", "strict"), ("s2", "light")])
        self.assertEqual(self.depth("s1", "lighten", "one step"), (0, "DEPTH s1 strict->light one step"))
        rc, out = self.depth("s1", "lighten", "one more step")
        self.assertEqual(rc, 1, out)
        self.assertTrue(out.startswith("DEPTH-REFUSED s1 light->lightest "), out)
        self.assertIn("floor", out)
        self.assertTrue([l for l in self.log_lines("DEPTH-REFUSED") if "floor" in l], self.repo.log())
        rc, out = self.depth("s1", "remove", "reviewer-commands", "same")
        self.assertEqual(rc, 1, out)
        self.assertTrue(out.startswith("DEPTH-REFUSED s1 light->lightest "), out)

    # ... a story planned `none` takes no change.
    def test_a_story_planned_none_takes_no_change(self):
        self.setup(PLAN, depths=[("s1", "none"), ("s2", "light")])
        for args in (("lighten", "why"), ("remove", "second-reviewer", "why"), ("add", "second-reviewer", "why")):
            with self.subTest(args=args):
                rc, out = self.depth("s1", *args)
                self.assertEqual(rc, 1, out)
                self.assertTrue(out.startswith("DEPTH-REFUSED s1 "), out)
        self.assertEqual(self.log_lines("DEPTH"), [])

    # With `FLOW_DEPTH_LOCK=1` a lightening (`lighten`, `remove`) is refused naming `FLOW_DEPTH_LOCK`; `add` still
    # works.
    def test_the_lock_refuses_a_lightening_naming_flow_depth_lock(self):
        self.setup(PLAN, depths=[("s1", "strict"), ("s2", "strict")], FLOW_DEPTH_LOCK="1")
        for args in (("lighten", "why"), ("remove", "second-reviewer", "why")):
            with self.subTest(args=args):
                rc, out = self.depth("s1", *args)
                self.assertEqual(rc, 1, out)
                self.assertTrue(out.startswith("DEPTH-REFUSED s1 strict->light "), out)
                self.assertIn("FLOW_DEPTH_LOCK", out)
        self.assertTrue([l for l in self.log_lines("DEPTH-REFUSED") if "FLOW_DEPTH_LOCK" in l], self.repo.log())
        self.assertEqual(self.log_lines("DEPTH"), [])
        self.assertTrue(self.to_review().endswith(" pair"))

    def test_the_lock_still_lets_a_story_be_made_stricter(self):
        self.setup(PLAN, depths=[("s1", "light"), ("s2", "light")], FLOW_DEPTH_LOCK="1")
        self.assertEqual(self.depth("s1", "add", "second-reviewer", "risky"), (0, "DEPTH s1 light->strict risky"))
        self.assertTrue(self.to_review().endswith(" pair"))

    # A reason is required (one line); an unknown story, block or action is a usage error.
    def test_a_missing_reason_an_unknown_story_block_or_action_is_a_usage_error(self):
        self.setup(PLAN, depths=[("s1", "strict"), ("s2", "strict")])
        bad = (("s1", "lighten"), ("s1", "remove", "second-reviewer"), ("s1", "add", "second-reviewer"),
               ("nosuch", "lighten", "why"), ("s1", "remove", "nosuchblock", "why"), ("s1", "flip", "why"), ())
        for args in bad:
            with self.subTest(args=args):
                rc, out = self.depth(*args)
                self.assertNotEqual(rc, 0, out)
                self.assertTrue(out.startswith("STOP "), out)
                self.assertIn("usage", out.lower())
        self.assertEqual(self.log_lines("DEPTH"), [])
        self.assertTrue(self.to_review().endswith(" pair"))

    # Edge case: `depth` on a story with a review under way or already passed is refused: the change would do
    # nothing.
    def test_depth_on_a_story_under_review_or_already_passed_is_refused(self):
        self.setup(PLAN, depths=[("s1", "strict"), ("s2", "strict")])
        self.to_review()
        rc, out = self.depth("s1", "lighten", "too late")
        self.assertEqual(rc, 1, out)
        self.assertTrue(out.startswith("DEPTH-REFUSED s1 "), out)
        self.answer(PASS + "\n%s\n\n" % SECOND + PASS)
        self.flow("next")
        self.assertIn("STORY-DONE s1 strict", self.repo.log())
        rc, out = self.depth("s1", "lighten", "still too late")
        self.assertEqual(rc, 1, out)
        self.assertTrue(out.startswith("DEPTH-REFUSED s1 "), out)
        self.assertEqual(self.log_lines("DEPTH"), [])


class DriveDepthOption(unittest.TestCase):
    # `feature-flow drive <feature> --depth "<story> <action> ... <reason>"` makes the same call before its loop
    # starts (repeatable), prints its line and carries on.
    def test_drive_makes_each_depth_call_before_its_loop_prints_the_lines_and_carries_on(self):
        import test_drive as td

        fx = td.Fixture(self, FLOW_SCOUTS="off", FLOW_TICKETS_PER_SESSION="99")
        for old in fx.repo.path("plans/f/tasks").glob("*.md"):
            old.unlink()
        for num, story in ((1, "s1"), (2, "s1"), (3, "s2"), (4, "s2")):
            header = ["Story: %s" % story, "Level: 2", "Touches: t.py"]
            path = fx.repo.path("plans/f/tasks/%02d-t%d.md" % (num, num))
            path.write_text(ticket(num, header, "%02d" % (num - 1) if num > 1 else "—"), encoding="utf-8")
        commands = fx.repo.path("plans/f/commands.md")
        commands.write_text(commands.read_text(encoding="utf-8") + "Story s1: strict\nStory s2: strict\n",
                            encoding="utf-8")
        fx.repo.commit("plan with stories")
        fx.start()
        done = fx.drive("--launcher", fx.fake(), "--depth", "s1 lighten first reason", "--depth",
                        "s2 remove second-reviewer second reason")
        self.assertEqual(done.returncode, 0, td.brief(done))
        lines = done.stdout.splitlines()
        self.assertIn("DEPTH s1 strict->light first reason", lines, td.brief(done))
        self.assertIn("DEPTH s2 strict->light second reason", lines, td.brief(done))
        log = fx.read(".feature-flow/state/flow-f.log").splitlines()
        events = [l.split(",", 2)[2] for l in log if l.count(",") >= 2]
        depth_at = [i for i, e in enumerate(events) if e.startswith("DEPTH ")]
        build_at = [i for i, e in enumerate(events) if e.split()[0] in ("BUILD", "STORY-BUILD")]
        self.assertEqual(len(depth_at), 2, events)
        self.assertTrue(build_at and max(depth_at) < min(build_at), events)  # before the loop made its first build
        self.assertTrue(td.wakes(done), td.brief(done))  # and the loop ran: it ended in a WAKE


if __name__ == "__main__":
    unittest.main()
