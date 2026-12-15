"""Story 1: a story with a level 3 ticket is one build, with one stricter story review that carries a checklist."""

import re
import unittest

from _story_case import NOLEVEL, SECOND, StoryCase

L3_MIDDLE = [("s1", []), ("s1", ["Level: 3"]), ("s1", []), ("s2", []), ("s2", []), ("s2", [])]


class LevelThreeTicketsShareTheStoryBuild(StoryCase):
    # A plan whose story `s1` (3 tickets) has a `Level: 3` ticket in the middle: the first `next` hands out one
    # `BUILD` for the first ticket, `prompt` lists the other two (the level 3 one too), and the log has
    # `STORY-BUILD s1 3`.
    def test_a_story_with_a_level_3_ticket_is_one_build_of_all_three_tickets(self):
        self.setup(L3_MIDDLE)
        rc, out = self.flow("next")
        self.assertTrue(out.startswith("BUILD %s 01 " % self.paths[1]), out)
        self.assertIn("STORY-BUILD s1 3", self.repo.log())
        prompt = self.flow("prompt")[1]
        at = [prompt.find(self.paths[n]) for n in (1, 2, 3)]
        self.assertTrue(all(i >= 0 for i in at), prompt)
        self.assertEqual(at, sorted(at))
        self.assertNotIn(self.paths[4], prompt)

    # The level 3 ticket gets no review of its own (no `REVIEW` line before the story's end) and no full gate of
    # its own: only Smoke, the quick check, the floor guard, the footprint and test first run on its commits.
    def test_the_level_3_ticket_has_no_review_and_no_full_gate_of_its_own(self):
        self.setup(L3_MIDDLE)
        self.flow("next")
        for num in (1, 2, 3):
            self.finish(num)
        rc, out = self.flow("next")
        self.assertTrue(out.startswith("REVIEW plans/f all "), out)  # the story's, not ticket 02's own
        events = self.events()
        self.assertEqual(events.count("GATE-QUICK"), 3, events)
        self.assertEqual(events.count("GATE-FULL"), 1, events)
        self.assertEqual(self.full_runs(), 1)
        self.assertLess(max(i for i, e in enumerate(events) if e == "GATE-QUICK"), events.index("GATE-FULL"))
        self.assertEqual(events.count("DONEWHEN-PASS"), 3, events)

    # A story's level is the highest level of its tickets. A story with a level 3 ticket whose commands.md depth
    # is `light` or `lightest` is reviewed at `strict` (a pair; the log has `STORY-LEVEL3 s1 <numbers>`).
    def test_a_story_planned_light_with_a_level_3_ticket_is_reviewed_as_a_pair(self):
        self.setup(L3_MIDDLE, depths=[("s1", "light"), ("s2", "light")])
        line = self.to_review()
        self.assertTrue(line.endswith(" pair"), line)
        self.assertEqual(self.flow("prompt")[1].count(SECOND), 1)
        self.assertRegex(self.repo.log(), r"STORY-LEVEL3 s1 .*02")

    def test_a_story_planned_lightest_with_a_level_3_ticket_is_reviewed_as_a_pair(self):
        self.setup(L3_MIDDLE, depths=[("s1", "lightest"), ("s2", "lightest")])
        line = self.to_review()
        self.assertTrue(line.endswith(" pair"), line)
        self.assertRegex(self.repo.log(), r"STORY-LEVEL3 s1 .*02")

    # ... one at `strict` stays `strict`.
    def test_a_story_planned_strict_with_a_level_3_ticket_stays_a_pair(self):
        self.setup(L3_MIDDLE, depths=[("s1", "strict"), ("s2", "light")])
        line = self.to_review()
        self.assertTrue(line.endswith(" pair"), line)
        self.assertRegex(self.repo.log(), r"STORY-LEVEL3 s1 .*02")
        self.assertEqual(len(self.log_lines("STORY-LEVEL3")), 1)

    # Each story-review prompt of such a story has a checklist: one line per level 3 ticket naming its number and
    # why it is level 3 (for example `Review: full`, a `Sensitive:` path, `Type: convert`, a declared `Level: 3`).
    def checklist_line(self, prompt, num, reason):
        lines = [l for l in prompt.splitlines() if re.search(r"\b%02d\b" % num, l) and reason in l]
        self.assertTrue(lines, "no checklist line for ticket %02d naming %r in:\n%s" % (num, reason, prompt))

    def test_the_checklist_names_a_ticket_that_declares_level_3(self):
        self.setup(L3_MIDDLE)
        self.to_review()
        self.checklist_line(self.flow("prompt")[1], 2, "Level: 3")

    def test_the_checklist_names_a_ticket_with_review_full(self):
        self.setup([("s1", []), ("s1", ["Review: full"]), ("s1", [])] + L3_MIDDLE[3:])
        self.to_review()
        self.checklist_line(self.flow("prompt")[1], 2, "Review: full")

    def test_the_checklist_names_a_ticket_with_a_sensitive_path(self):
        self.setup([("s1", []), ("s1", [NOLEVEL, "Touches: w2/, src/auth/x.txt"]), ("s1", [])] + L3_MIDDLE[3:])
        rc, out = self.flow("next")
        self.assertTrue(out.startswith("BUILD %s 01 " % self.paths[1]), out)
        self.finish(1)
        # level 3 comes from the built diff: ticket 02's commit changes a `Sensitive:` path
        self.finish(2, hook=lambda num: (self.repo.path("src/auth").mkdir(parents=True, exist_ok=True),
                                         self.repo.path("src/auth/x.txt").write_text("x\n", encoding="utf-8")))
        self.finish(3)
        rc, out = self.flow("next")
        self.assertTrue(out.startswith("REVIEW plans/f all "), out)
        self.checklist_line(self.flow("prompt")[1], 2, "Sensitive")

    def test_the_checklist_names_a_ticket_of_type_convert(self):
        self.setup([("s1", []), ("s1", ["Type: convert"]), ("s1", [])] + L3_MIDDLE[3:])
        self.to_review()
        self.checklist_line(self.flow("prompt")[1], 2, "convert")

    def test_both_prompts_of_the_pair_carry_the_checklist(self):
        self.setup(L3_MIDDLE)
        self.to_review()
        prompt = self.flow("prompt")[1]
        first, second = prompt.split(SECOND)
        for part in (first, second):
            self.checklist_line(part, 2, "Level: 3")

    # A level 3 ticket outside any story (in a plan with stories) is still built alone with its own reviews.
    def test_a_level_3_ticket_outside_any_story_is_built_alone_with_its_own_review(self):
        self.setup(L3_MIDDLE + [(None, ["Level: 3"])])
        rc, out = self.flow("next")
        self.assertTrue(out.startswith("BUILD %s 01 " % self.paths[1]), out)
        self.assertIn("STORY-BUILD s1 3", self.repo.log())  # the story first: all three tickets in one build
        for num in (1, 2, 3):
            self.finish(num)
        seen = self.drive(until=lambda line: line.startswith("BUILD %s" % self.paths[7]))
        self.assertTrue(seen[-1].startswith("BUILD %s 07 " % self.paths[7]), seen)
        self.assertEqual(self.log_lines("STORY-BUILD"), ["STORY-BUILD s1 3", "STORY-BUILD s2 3"])
        self.finish(7)
        rc, out = self.flow("next")
        self.assertTrue(out.startswith("REVIEW %s 07 " % self.paths[7]), out)  # its own review

    # Edge case: level 3 ticket is the only open ticket left of its story: built alone, but its review is the
    # story's, deferred, not its own pair.
    def test_a_level_3_ticket_left_alone_is_built_alone_and_reviewed_with_its_story(self):
        self.setup([("s1", []), ("s1", []), ("s1", ["Level: 3"])] + L3_MIDDLE[3:])
        rc, out = self.flow("next")
        self.assertTrue(out.startswith("BUILD %s 01 " % self.paths[1]), out)
        self.assertIn("STORY-BUILD s1 3", self.repo.log())
        self.finish(1)
        self.finish(2)
        rc, out = self.flow("next")
        self.assertTrue(out.startswith("BUILD %s 03 " % self.paths[3]), out)
        self.finish(3)
        rc, out = self.flow("next")
        self.assertTrue(out.startswith("REVIEW plans/f all "), out)  # the story's review, not ticket 03's own
        self.assertTrue(out.endswith(" pair"), out)
        self.assertEqual(self.events().count("GATE-FULL"), 1)

if __name__ == "__main__":
    unittest.main()
