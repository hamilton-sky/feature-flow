"""Story 3: a failed story review or story-end full run reopens the failing ticket and every later one of the story."""

import unittest

from _story_case import FAIL_02, StoryCase

PLAN = [("s1", []), ("s1", []), ("s1", []), ("s2", []), ("s2", []), ("s2", [])]
FAIL_UNKNOWN = "FEATURE\n1. major x.py (ticket 09): wrong - fix it\n\nREVIEW: FAIL\n"


class AFailingStoryRebuildsFromTheFailingTicket(StoryCase):
    def build_story(self, bad_ticket=None):
        """Build the three tickets of s1 in one build (a bad.txt in ticket bad_ticket's folder fails the full run)."""
        rc, out = self.flow("next")
        self.assertTrue(out.startswith("BUILD %s 01 " % self.paths[1]), out)
        for num in (1, 2, 3):
            self.finish(num, "bad.txt" if num == bad_ticket else "x.txt")
        return self.flow("next")

    # A story review that fails with a finding naming ticket 02 of a 3 ticket story reopens 02 and 03 (both
    # `Status: open`, the findings in 02, a one-line note in 03); 01 stays resolved. The next `BUILD` starts at 02
    # and its prompt lists 03.
    def test_a_failed_story_review_naming_ticket_02_reopens_02_and_03(self):
        self.setup(PLAN)
        self.assertTrue(self.build_story()[1].startswith("REVIEW plans/f all "))
        before = self.text(3)
        self.answer(FAIL_02)
        rc, out = self.flow("next")
        self.assertTrue(out.startswith("BUILD %s 02 " % self.paths[2]), out)
        self.assertEqual(self.status(1), "Status: resolved")
        self.assertEqual(self.status(2), "Status: open")
        self.assertEqual(self.status(3), "Status: open")
        self.assertIn("## Review findings", self.text(2))
        self.assertIn("wrong - fix it", self.text(2))
        note = [l for l in self.text(3).splitlines() if l not in before.splitlines() and l.strip()
                and not l.startswith("Status:")]
        self.assertTrue(note, "ticket 03 carries a note on why it is open again")
        self.assertTrue(any("02" in l for l in note), note)
        prompt = self.flow("prompt")[1]
        self.assertIn(self.paths[2], prompt)
        self.assertIn(self.paths[3], prompt)

    # A story-end full Test run that fails at ticket 02's last commit does the same.
    def test_a_story_end_full_run_failing_at_ticket_02_reopens_02_and_03(self):
        self.setup(PLAN)
        rc, out = self.build_story(bad_ticket=2)
        self.assertTrue(out.startswith("BUILD %s 02 " % self.paths[2]), out)
        self.assertEqual(self.status(1), "Status: resolved")
        self.assertEqual(self.status(2), "Status: open")
        self.assertEqual(self.status(3), "Status: open")
        self.assertIn("## Review findings", self.text(2))
        self.assertIn(self.paths[3], self.flow("prompt")[1])

    # A failure at the last ticket reopens only that ticket.
    def test_a_story_end_full_run_failing_at_the_last_ticket_reopens_only_that_ticket(self):
        # what follows ticket 02 is reopened with it, but nothing follows ticket 03
        self.setup(PLAN)
        rc, out = self.build_story(bad_ticket=2)
        self.assertEqual([self.status(n) for n in (1, 2, 3)], ["Status: resolved", "Status: open", "Status: open"])
        self.setup(PLAN)
        rc, out = self.build_story(bad_ticket=3)
        self.assertTrue(out.startswith("BUILD %s 03 " % self.paths[3]), out)
        self.assertEqual([self.status(n) for n in (1, 2, 3)], ["Status: resolved", "Status: resolved", "Status: open"])
        # the same for a finding that names a ticket outside the story: the last ticket and what follows (just it)
        self.setup(PLAN)
        self.assertTrue(self.build_story()[1].startswith("REVIEW plans/f all "))
        self.answer(FAIL_UNKNOWN)
        rc, out = self.flow("next")
        self.assertTrue(out.startswith("BUILD %s 03 " % self.paths[3]), out)
        self.assertEqual([self.status(n) for n in (1, 2, 3)], ["Status: resolved", "Status: resolved", "Status: open"])

    # A reopened story ticket is not built alone (the story's tickets are built in one build again) ...
    def test_the_reopened_tickets_are_built_in_one_build_again(self):
        self.setup(PLAN)
        self.assertTrue(self.build_story()[1].startswith("REVIEW plans/f all "))
        self.answer(FAIL_02)
        self.flow("next")
        self.assertEqual(self.log_lines("STORY-BUILD"), ["STORY-BUILD s1 3", "STORY-BUILD s1 2"], self.repo.log())
        self.finish(2)
        self.finish(3)
        rc, out = self.flow("next")
        self.assertTrue(out.startswith("REVIEW plans/f all "), out)

    # ... and the round limit (`FLOW_MAX_REVIEW_ROUNDS`) counts the failure once, not once per reopened ticket.
    def test_the_round_limit_counts_the_failure_once_not_once_per_reopened_ticket(self):
        self.setup(PLAN, FLOW_MAX_REVIEW_ROUNDS="1")
        self.assertTrue(self.build_story()[1].startswith("REVIEW plans/f all "))
        self.answer(FAIL_02)
        rc, out = self.flow("next")
        self.assertTrue(out.startswith("BUILD %s 02 " % self.paths[2]), out)
        self.assertEqual(self.status(3), "Status: open")  # two tickets reopened, one round used


if __name__ == "__main__":
    unittest.main()
