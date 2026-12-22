"""Exercise claims and recovery through the real scheduler and Git worktrees."""

import sys
import unittest

from helpers import ROOT
import test_story_drive as base

sys.path.insert(0, str(ROOT))
from skywrights.commands import retro, retro_events
from skywrights.plan import stories


class StoryClaims(unittest.TestCase):
    def session(self):
        case = base.StoryDrive("setup")
        self.addCleanup(case.doCleanups)
        case.setup([("a", [])] * 2, depths=[("a", "light")], chained=False)
        case.advance(1)
        return case

    def test_builder_cannot_resolve(self):
        d = self.session()
        code, prompt = d.flow("prompt")
        self.assertEqual(code, 0, prompt)
        self.assertIn("Status: submitted", prompt)
        self.assertNotIn("Status: resolved", prompt)
        d.repo.set_status(d.paths[1], "resolved")
        d.repo.commit("skip verification")
        self.assertIn("Only the conductor resolves", d.flow("next")[1])
        self.assertNotIn("TICKET-VERIFIED", d.repo.log())

    def test_other_ticket_cannot_be_preempted(self):
        d = self.session()
        d.repo.set_status(d.paths[2], "resolved")
        d.finish(1)
        self.assertIn("changed another ticket", d.flow("next")[1])

    def test_takeover_keeps_verified_work_and_dirty_edits(self):
        d = self.session()
        d.finish(1, handoff="Reuse the reader.")
        d.advance(2)
        path = d.repo.path("partial")
        path.write_text("preserve", encoding="utf-8")
        self.assertIn("uncommitted", d.flow("next")[1])
        code, line = d.repo.flow("start", takeover="1")
        self.assertEqual(code, 0, line)
        self.assertIn("another session", d.flow("next")[1])
        d.env["session"] = line.split()[1]
        self.assertIn("uncommitted", d.flow("next")[1])
        self.assertEqual(path.read_text(encoding="utf-8"), "preserve")
        path.unlink()
        d.advance(2)
        self.assertIn("Reuse the reader.", d.flow("prompt")[1])
        d.finish(2)
        self.assertTrue(d.flow("next")[1].startswith("REVIEW "))
        self.assertEqual(d.repo.log().count("STORY-CLAIM "), 1)
        self.assertEqual(d.repo.log().count("STORY-RESUME "), 1)
        self.assertEqual(d.repo.log().count("TICKET-VERIFIED "), 2)

    def test_unmatched_quick_falls_back_to_test_before_next_claim(self):
        d = self.session()
        d.finish(1, name="file.other")
        d.advance(2)
        self.assertTrue(d.counts.exists())
        self.assertIn("STORY-TEST-FALLBACK a", d.repo.log())

    def test_new_draft_explains_grouping(self):
        d = self.session()
        plan = d.repo.path("plans/f")
        self.assertIn("Grouping: stories", stories.grouping_problem(plan))
        spec = plan / "spec.md"
        spec.write_text("Grouping: tickets independent\n", encoding="utf-8")
        self.assertTrue(stories.grouping_problem(plan))
        spec.write_text("Grouping: stories shared reader and writer\n", encoding="utf-8")
        self.assertFalse(stories.grouping_problem(plan))

        for line in ("Grouping: stories, shared state", "Grouping: stories. Related work"):
            spec.write_text(line)
            self.assertFalse(stories.grouping_problem(plan))
        for line in ("Grouping: stories, ", "Grouping: stories, ...", "Grouping: storiesX reason",
                     "Grouping: tickets, wrong", "Grouping: stories reason\nGrouping: stories reason"):
            spec.write_text(line)
            self.assertTrue(stories.grouping_problem(plan))

    def test_retro_counts_without_free_text(self):
        rows = [(None, "01", e, "a private detail") for e in ("STORY-CLAIM", "TICKET-VERIFIED", "STORY-RESUME")]
        counts = retro_events.story_counts(rows)
        counts["a"]["secret"] = 4
        report = retro.summary("f", {"stories": counts})
        self.assertEqual(report["stories"]["a"], dict(claims=1, verifications=1, resumes=1))
        self.assertIn("Story a", retro.render(report, "markdown"))
        self.assertNotIn("private", retro.render(report, "json"))
