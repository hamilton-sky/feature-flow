"""Who reviews and when, by mode: the mode's review cadence is the one thing that decides it.

fix and small: one reviewer, once, after the last ticket. feature: one reviewer per story, then one of the whole
delivery. careful: the same cadence with a pair of reviewers for each story or checkpoint. Every reviewer's prompt carries the same checklist.
"""

import unittest

from skywrights.conductor import prompts
import test_story_drive


class Cadence(unittest.TestCase):
    def run_plan(self, spec, mode, depths=()):
        """Build every ticket, pass every review; [(who reviewed, tickets built so far, prompt)] in order."""
        drive = test_story_drive.StoryDrive("setup")  # the story drive's fixture, without its tests
        self.addCleanup(drive.doCleanups)
        drive.setup(spec, depths=depths, extra="Mode: %s\n" % mode)
        built, seen = 0, []
        for _ in range(60):
            rc, line = drive.flow("next")
            self.assertEqual(rc, 0, line)
            word = line.split()[0]
            if word == "DONE":
                return seen
            if word == "BUILD":
                drive.finish(int(line.split()[2]))
                built += 1
                continue
            self.assertEqual(word, "REVIEW", line)
            prompt = drive.flow("prompt")[1]
            if line.split()[-1] == "pair":
                who = "story pair" if "Review story `" in prompt else "checkpoint pair"
                path = drive.repo.paired_replies(test_story_drive.PASS, test_story_drive.PASS)
            else:
                who = ("story" if "Review story `" in prompt else "end" if "whole feature" in prompt else "ticket")
                drive.reply.write_text(test_story_drive.PASS, encoding="utf-8")
                path = str(drive.reply)
            seen.append((who, built, prompt))
            self.assertEqual(drive.flow("verdict", path), (0, "OK"))
        self.fail("no DONE")

    def test_fix_has_one_reviewer_after_the_last_ticket(self):
        seen = self.run_plan([(None, []), (None, [])], "fix")
        self.assertEqual([(who, built) for who, built, _ in seen], [("end", 2)])

    def test_small_has_one_reviewer_after_the_last_ticket(self):
        seen = self.run_plan([(None, []), (None, []), (None, [])], "small")
        self.assertEqual([(who, built) for who, built, _ in seen], [("end", 3)])

    def test_feature_has_one_reviewer_per_story_then_one_at_the_end(self):
        seen = self.run_plan([("s1", []), ("s1", []), ("s2", []), ("s2", [])], "feature",
                             depths=(("s1", "light"), ("s2", "light")))
        self.assertEqual([(who, built) for who, built, _ in seen], [("story", 2), ("story", 4), ("end", 4)])

    def test_careful_has_a_pair_per_story_then_one_reviewer_at_the_end(self):
        seen = self.run_plan([("s1", []), ("s1", []), ("s2", []), ("s2", [])], "careful",
                             depths=(("s1", "light"), ("s2", "light")))
        self.assertEqual([(who, built) for who, built, _ in seen], [("story pair", 2), ("story pair", 4), ("end", 4)])

    def test_careful_without_stories_has_a_pair_at_each_checkpoint_then_one_reviewer_at_the_end(self):
        seen = self.run_plan([(None, [])] * 4, "careful")
        self.assertEqual([(who, built) for who, built, _ in seen], [("checkpoint pair", 3), ("end", 4)])

    def test_every_kind_of_review_carries_the_checklist(self):
        feature = self.run_plan([("s1", []), ("s1", []), ("s2", []), ("s2", [])], "feature",
                                depths=(("s1", "light"), ("s2", "light")))
        careful = self.run_plan([(None, [])] * 4, "careful")
        for who, _, prompt in feature + careful:
            with self.subTest(who=who):
                self.assertIn(prompts.REVIEW_CHECKLIST, prompt)
        self.assertEqual({who for who, _, _ in feature + careful}, {"story", "end", "checkpoint pair"})


if __name__ == "__main__":
    unittest.main()
