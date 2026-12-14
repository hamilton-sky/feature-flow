"""Story 3: the full Test and the review run once per story, at the depth the plan sets."""

import re
import unittest

from story_support import SECOND, StoryRun, story_plan

FAIL_NAMING_02 = "FEATURE\n1. major x.py (ticket 02): wrong - fix it\n\nREVIEW: FAIL\n"
FAIL_NAMING_NONE = "FEATURE\n1. major x.py: wrong - fix it\n\nREVIEW: FAIL\n"


def is_review(seen, line):
    return line.startswith("REVIEW")


class Story3Depth(unittest.TestCase):
    def to_review(self, depth, stories=None, **kw):
        stories = stories or {"s1": 3, "s2": 3}
        run = StoryRun(self, story_plan(stories), [(name, depth) for name in stories], **kw)
        seen = run.drive(until=is_review)
        self.assertTrue(seen[-1][2].startswith("REVIEW plans/f all "), "the story's review was not handed out: %s" % seen[-1][2])
        return run, seen[-1][2]

    # `strict`: after the full Test passes, the story's review is a pair (`REVIEW ... pair`, two prompts).
    def test_strict_is_a_pair_review_with_two_prompts(self):
        run, line = self.to_review("strict")
        self.assertTrue(line.startswith("REVIEW plans/f all ") and line.endswith(" pair"), line)
        self.assertEqual(run.flow("prompt")[1].count(SECOND), 1)
        self.assertEqual(run.count("GATE-FULL"), 1)

    # `light`: one reviewer (`REVIEW` without `pair`).
    def test_light_is_one_reviewer(self):
        run, line = self.to_review("light")
        self.assertTrue(line.startswith("REVIEW plans/f all "), line)
        self.assertFalse(line.endswith(" pair"), line)
        self.assertNotIn(SECOND, run.flow("prompt")[1])
        self.assertEqual(run.count("GATE-FULL"), 1)

    # `lightest`: one reviewer whose prompt says to read the diff only and run no command.
    def test_lightest_is_one_reviewer_told_to_read_the_diff_only_and_run_no_command(self):
        run, line = self.to_review("lightest")
        self.assertTrue(line.startswith("REVIEW plans/f all "), line)
        self.assertFalse(line.endswith(" pair"), line)
        prompt = run.flow("prompt")[1].lower()
        self.assertNotIn(SECOND.lower(), prompt)
        self.assertRegex(prompt, r"diff only|only the diff|read the diff|reads? the diff")
        self.assertRegex(prompt, r"run no command|no command|not run any command|don't run any command|do not run a")
        self.assertEqual(run.count("GATE-FULL"), 1)  # the conductor's full Test still runs at the story's end

    # `none`: no story review; the next story's `BUILD` follows, and the final feature review at the end still
    # covers the story's tickets.
    def test_none_has_no_story_review_and_the_next_story_builds_at_once(self):
        run = StoryRun(self, story_plan({"s1": 3, "s2": 3}), [("s1", "none"), ("s2", "none")])
        seen = run.drive()
        self.assertEqual([s[0] for s in seen], ["BUILD", "BUILD", "REVIEW", "DONE"], seen)
        self.assertEqual([s[1] for s in seen[:2]], ["01", "04"])
        self.assertEqual(seen[2][1], "all")  # the one review is the final feature review
        self.assertEqual(run.count("GATE-FULL"), 2)

    # A passed story logs `STORY-DONE <name> <depth>`.
    def test_a_passed_story_logs_story_done_with_its_depth(self):
        run, line = self.to_review("light")
        self.assertEqual(run.reply_for(line, None), (0, "OK"))
        self.assertIn("STORY-DONE s1 light", run.repo.log())
        out = run.next()
        self.assertTrue(out.startswith("BUILD %s 04 " % run.paths[4]), out)

    # A review that fails sends the story back: `next` hands out a `BUILD` for the ticket the first blocker or
    # major finding names, and its findings are in that ticket. The story then goes through its full Test and its
    # review again.
    def test_a_failed_review_reopens_the_named_ticket_and_the_story_runs_its_full_test_and_review_again(self):
        run, line = self.to_review("light")
        self.assertEqual(run.reply_for(line, FAIL_NAMING_02), (0, "OK"))
        out = run.next()
        self.assertTrue(out.startswith("BUILD %s 02 " % run.paths[2]), out)
        text = run.ticket_file(2)
        self.assertIn("Status: open", text)
        self.assertIn("## Review findings", text)
        self.assertIn("wrong - fix it", text)
        self.assertIn("STORY-FAIL s1", run.repo.log())
        run.build_story(2)
        again = run.next()
        self.assertTrue(again.startswith("REVIEW plans/f all "), again)
        self.assertEqual(run.count("GATE-FULL"), 2)

    # ... (the story's last ticket when none is named)
    def test_a_failed_review_that_names_no_ticket_reopens_the_last_ticket_of_the_story(self):
        run, line = self.to_review("light")
        self.assertEqual(run.reply_for(line, FAIL_NAMING_NONE), (0, "OK"))
        out = run.next()
        self.assertTrue(out.startswith("BUILD %s 03 " % run.paths[3]), out)
        self.assertIn("wrong - fix it", run.ticket_file(3))

    # A ticket that is level 3 (a `Sensitive:` path in its diff, `Level: 3`, `Review: full` or `Type: convert`) is
    # built alone and keeps its own reviews.
    def test_a_level_3_ticket_is_built_alone_and_keeps_its_own_review(self):
        spec = story_plan({"s1": 4}, extra_first={("s1", 0): ["Level: 3"]})
        run = StoryRun(self, spec, [("s1", "light")])
        out = run.next()
        self.assertTrue(out.startswith("BUILD %s 01 " % run.paths[1]), out)
        self.assertNotIn(run.paths[2], run.flow("prompt")[1])
        run.build_story(1)
        own = run.next()
        self.assertTrue(own.startswith("REVIEW %s 01 " % run.paths[1]), own)
        self.assertEqual(run.reply_for(own, None), (0, "OK"))
        out = run.next()
        self.assertTrue(out.startswith("BUILD %s 02 " % run.paths[2]), out)
        prompt = run.flow("prompt")[1]
        at = [prompt.find(run.paths[n]) for n in (2, 3, 4)]
        self.assertTrue(all(i >= 0 for i in at) and at == sorted(at), prompt)
        run.build_story(2)
        review = run.next()
        self.assertTrue(review.startswith("REVIEW plans/f all "), review)

    # Edge: a story review that fails five times stops the run for the user, as the checkpoint's round limit does.
    def test_a_story_review_that_keeps_failing_stops_the_run_for_the_user(self):
        run, line = self.to_review("light")
        fails = 0
        while True:
            self.assertEqual(run.reply_for(line, FAIL_NAMING_02), (0, "OK"))
            fails += 1
            out = run.next()
            if out.startswith("STOP"):
                break
            self.assertTrue(out.startswith("BUILD %s 02 " % run.paths[2]), out)
            self.assertLessEqual(fails, 6, "the run never stopped")
            run.build_story(2)
            line = run.next()
            self.assertTrue(line.startswith("REVIEW"), line)
        self.assertGreaterEqual(fails, 3)
        self.assertRegex(out, r"(?i)user")


if __name__ == "__main__":
    unittest.main()
