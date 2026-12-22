"""A story's review at the depth the plan sets: strict is a pair, light one reviewer, lightest one reviewer who
reads the diff only, none no story review. A failed review reopens the ticket its finding names."""

import unittest

import test_story_drive as base

SECOND = "=== SECOND REVIEWER ==="
PLAN = [("s1", []), ("s1", []), ("s1", []), ("s2", []), ("s2", []), ("s2", [])]
FAIL_02 = "FEATURE\n1. major x.py (ticket 02): wrong - fix it\n\nREVIEW: FAIL\n"
FAIL_NONE = "FEATURE\n1. major x.py: wrong - fix it\n\nREVIEW: FAIL\n"


class StoryReview(unittest.TestCase):
    def setUp(self):
        self.d = base.StoryDrive("setup")  # the story build's own fixture, used without its tests
        self.addCleanup(self.d.doCleanups)

    def __getattr__(self, name):
        if name == "d":
            raise AttributeError(name)
        return getattr(self.d, name)

    def to_review(self, depth, plan=PLAN, names=("s1", "s2")):
        self.d.setup(plan, depths=[(name, depth) for name in names])
        seen = self.drive(until=lambda line: line.startswith("REVIEW"))
        self.assertTrue(seen[-1].startswith("REVIEW plans/f all "), seen)
        return seen[-1]

    def answer(self, text):
        if "=== SECOND REVIEWER ===" in text:
            result = self.flow("verdict", self.repo.paired_replies(*text.split("=== SECOND REVIEWER ===")))
            self.assertEqual(result, (0, "OK"))
            return result
        self.reply.write_text(text, encoding="utf-8")
        self.assertEqual(self.flow("verdict", str(self.reply)), (0, "OK"))

    def test_strict_final_review_rejects_double_verdict_in_one_job(self):
        self.to_review("strict")
        path = self.repo.paired_replies("REVIEW: PASS\nSTATUS: done\nREVIEW: PASS\n", base.PASS)
        self.assertTrue(self.flow("verdict", path)[1].startswith("RETRY"))
        self.assertNotEqual(self.repo.state()["verdict"], "pass")

    def test_strict_is_a_pair_with_two_prompts_and_one_fail_fails_the_story(self):
        line = self.to_review("strict")
        self.assertTrue(line.endswith(" pair"), line)
        prompt = self.flow("prompt")[1]
        self.assertEqual(prompt.count(SECOND), 1)
        self.answer(base.PASS + "\n%s\n\n" % SECOND + FAIL_02)
        out = self.flow("next")[1]
        self.assertTrue(out.startswith("BUILD %s 02 " % self.paths[2]), out)

    def test_a_strict_pair_that_both_pass_passes_the_story(self):
        self.to_review("strict")
        self.answer(base.PASS + "\n%s\n\n" % SECOND + base.PASS)
        out = self.flow("next")[1]
        self.assertTrue(out.startswith("BUILD %s 04 " % self.paths[4]), out)
        self.assertIn("STORY-DONE s1 strict", self.repo.log())

    def test_light_is_one_reviewer(self):
        line = self.to_review("light")
        self.assertFalse(line.endswith(" pair"), line)
        self.assertNotIn(SECOND, self.flow("prompt")[1])
        self.assertNotIn("diff only", self.flow("prompt")[1].lower())

    def test_lightest_is_one_reviewer_who_reads_the_diff_only(self):
        line = self.to_review("lightest")
        self.assertFalse(line.endswith(" pair"), line)
        prompt = self.flow("prompt")[1].lower()
        self.assertNotIn(SECOND.lower(), prompt)
        self.assertIn("diff-only review of a story, run no command", prompt)

    def level_3_plan(self, *header):
        return [("s1", []), ("s1", list(header) or ["Level: 3"]), ("s1", [])] + PLAN[3:]

    def test_a_light_story_with_a_level_3_ticket_is_a_pair_that_names_the_ticket_and_why(self):
        line = self.to_review("light", self.level_3_plan())
        self.assertTrue(line.endswith(" pair"), line)
        prompt = self.flow("prompt")[1]
        self.assertEqual(prompt.count(SECOND), 1)
        for part in prompt.split(SECOND):
            self.assertRegex(part, r"(?m)^.*\b02\b.*Level: 3.*$")
        self.assertIn("STORY-LEVEL3 s1 02", self.repo.log())

    def test_a_strict_story_with_a_level_3_ticket_is_a_pair_that_names_the_ticket(self):
        line = self.to_review("strict", self.level_3_plan())
        self.assertTrue(line.endswith(" pair"), line)
        self.assertRegex(self.flow("prompt")[1], r"(?m)^.*\b02\b.*Level: 3.*$")

    def test_a_story_with_a_sensitive_path_ticket_is_a_pair_that_names_the_path(self):
        def touch_auth(num, built):
            if num == 2:
                path = self.repo.path("src/auth/x.txt")
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("x\n", encoding="utf-8")

        self.d.setup([("s1", []), ("s1", ["Touches: w2/, src/auth/"]), ("s1", [])] + PLAN[3:],
                     depths=[("s1", "light"), ("s2", "light")])
        seen = self.drive(hook=touch_auth, until=lambda line: line.startswith("REVIEW"))
        self.assertTrue(seen[-1].endswith(" pair"), seen)
        self.assertRegex(self.flow("prompt")[1], r"(?m)^.*\b02\b.*Sensitive.*$")

    def test_a_none_story_with_a_level_3_ticket_stays_none(self):
        self.d.setup(self.level_3_plan(), depths=[("s1", "none"), ("s2", "none")])
        seen = self.drive(until=lambda line: line.startswith("REVIEW"))
        self.assertEqual(seen[-1].split()[2], "all")
        self.assertIn("STORY-DONE s1 none", self.repo.log())

    def test_none_has_no_story_review_and_the_final_review_names_its_tickets(self):
        self.d.setup(PLAN, depths=[("s1", "none"), ("s2", "none")])
        seen = self.drive(until=lambda line: line.startswith("REVIEW"))
        self.assertEqual([line.split()[0] for line in seen], ["BUILD"] * 6 + ["REVIEW"], seen)
        self.assertEqual(seen[-1].split()[2], "all")
        self.assertIn("01, 02, 03, 04, 05, 06", self.flow("prompt")[1])
        self.answer(base.PASS)
        self.assertTrue(self.flow("next")[1].startswith("DONE"))
        self.assertEqual(self.events().count("GATE-FULL"), 2)
        self.assertEqual(self.events().count("STORY-DONE"), 2)
        self.assertIn("STORY-DONE s1 none", self.repo.log())

    def test_a_none_story_followed_by_a_light_story_reviews_only_the_light_one(self):
        self.d.setup(PLAN, depths=[("s1", "none"), ("s2", "light")])
        seen = self.drive(until=lambda line: line.startswith("REVIEW"))
        self.assertEqual(seen[-1].split()[1], "plans/f")
        self.assertEqual([line.split()[0] for line in seen], ["BUILD"] * 6 + ["REVIEW"], seen)
        self.assertIn("04, 05, 06", self.flow("prompt")[1])
        self.assertNotIn("01, 02", self.flow("prompt")[1])

    def test_a_pass_removes_only_the_stories_tickets_from_deferred(self):
        self.to_review("light")
        self.assertEqual(self.repo.state().get("deferred", "").count(":"), 3)
        self.answer(base.PASS)
        self.flow("next")
        self.assertIn("STORY-DONE s1 light", self.repo.log())
        self.assertNotIn("FEATURE-PASS", self.repo.log())
        self.assertEqual(self.repo.state().get("deferred", "").count(":"), 0)
        out = self.flow("next")[1]
        self.assertTrue(out.startswith("BUILD %s 04 " % self.paths[4]), out)

    def test_a_recorded_pass_that_judge_rejects_leaves_no_story_done(self):
        self.to_review("light")
        self.answer(base.PASS)
        ticket = self.repo.path(self.paths[1])
        ticket.write_text(ticket.read_text(encoding="utf-8") + "\nreviewer edit\n", encoding="utf-8")
        again = self.flow("next")[1]
        self.assertTrue(again.startswith("REVIEW plans/f all "), again)
        self.assertNotIn("STORY-DONE", self.repo.log())
        self.assertIn("EDIT-UNDONE", self.repo.log())

    def test_a_failed_review_reopens_the_named_ticket_and_the_ones_after_it_and_the_story_runs_again(self):
        self.to_review("light")
        self.answer(FAIL_02)
        out = self.flow("next")[1]
        self.assertTrue(out.startswith("BUILD %s 02 " % self.paths[2]), out)
        text = self.repo.path(self.paths[2]).read_text(encoding="utf-8")
        self.assertIn("Status: claimed", text)
        self.assertIn("wrong - fix it", text)
        self.assertIn("STORY-FAIL s1", self.repo.log())
        self.assertEqual(list(self.repo.path("plans/f/tasks").glob("*fixes*")), [])
        self.assertIn("Status: resolved", self.repo.path(self.paths[1]).read_text(encoding="utf-8"))
        third = self.repo.path(self.paths[3]).read_text(encoding="utf-8")
        self.assertIn("Status: open", third)
        self.assertIn("ticket 02 failed (story review of s1); this ticket was built on it and is built again", third)
        self.assertEqual(self.repo.state()["checkpoint_round"], "1")
        self.assertIn(self.paths[3], self.flow("prompt")[1])
        self.assertEqual([e for e in self.events() if e == "STORY-BUILD"], ["STORY-BUILD"])
        self.finish(2)
        self.advance(3)
        self.finish(3)
        again = self.flow("next")[1]
        self.assertTrue(again.startswith("REVIEW plans/f all "), again)
        self.assertEqual(self.events().count("GATE-FULL"), 2)

    def test_a_failed_review_that_names_no_ticket_reopens_the_last_one(self):
        self.to_review("light")
        self.answer(FAIL_NONE)
        out = self.flow("next")[1]
        self.assertTrue(out.startswith("BUILD %s 03 " % self.paths[3]), out)
        self.assertIn("Status: resolved", self.repo.path(self.paths[2]).read_text(encoding="utf-8"))
        self.assertIn("Status: claimed", self.repo.path(self.paths[3]).read_text(encoding="utf-8"))

    def test_first_ticket_repair_keeps_original_story_diff_for_both_reviewers(self):
        first = self.to_review("strict", [("s1", []), ("s1", [])], names=("s1",))
        original = first.split()[3]
        self.answer(FAIL_02.replace("ticket 02", "ticket 01") + "\n%s\n\n" % SECOND + base.PASS)
        for number in (1, 2):
            self.advance(number)
            self.finish(number)
        code, second = self.flow("next")
        self.assertEqual((code, second), (0, first))
        parts = self.flow("prompt")[1].split(SECOND)
        self.assertEqual(len(parts), 2)
        for part in parts:
            self.assertIn(f"from commit `{original}` to HEAD", part)
        self.answer(base.PASS + "\n%s\n\n" % SECOND + base.PASS)
        self.assertTrue(self.flow("next")[1].startswith("DONE"))
        self.assertNotIn("story_review_base.s1", self.repo.state())

    def test_story_repair_scouts_when_orientation_is_missing_or_scope_changes(self):
        for returned, repaired_file in ((True, "x.txt"), (True, "added.txt"), (False, "x.txt")):
            with self.subTest(returned=returned, repaired_file=repaired_file):
                self.d.setup([("s1", [])], depths=[("s1", "strict")], scouts="on")
                self.assertTrue(self.drive(until=lambda line: line.startswith("REVIEW"))[-1].endswith(" pair"))
                rc, listed = self.flow("scouts")
                self.assertEqual(rc, 0, listed)
                self.assertTrue(listed.startswith("SCOUT 1 flow-scout "), listed)
                if returned:
                    self.repo.path(listed.split(maxsplit=3)[3]).write_text("Original scout findings\n", encoding="utf-8")
                    self.assertEqual(self.flow("prompt")[1].count("Original scout findings"), 2)
                self.answer(FAIL_NONE + "\n%s\n\n" % SECOND + base.PASS)
                self.advance(1)
                self.finish(1, name=repaired_file)
                rc, review = self.flow("next")
                self.assertEqual(rc, 0, review)
                self.assertTrue(review.endswith(" pair"), review)
                rc, listed = self.flow("scouts")
                self.assertEqual(rc, 0, listed)
                if returned and repaired_file == "x.txt":
                    self.assertEqual(listed, "NONE")
                else:
                    self.assertTrue(listed.startswith("SCOUT 1 flow-scout "), listed)
                prompt = self.flow("prompt")[1]
                self.assertEqual(prompt.count(SECOND), 1)
                self.assertNotIn("Original scout findings", prompt)
                self.assertEqual(self.events().count("GATE-FULL"), 2)

    def test_repeated_api_conflict_requests_one_comparison_before_build(self):
        self.to_review("strict", [("s1", [])], ("s1",))
        prompt = self.flow("prompt")[1]
        self.assertIn("Review story", prompt)
        self.assertNotIn("built in fast mode", prompt)
        fail = "1. major API-CONFLICT public callers require the old signature (ticket 01)\n\nREVIEW: FAIL\n"
        for n in range(3):
            self.answer(fail + "\n%s\n\n" % SECOND + base.PASS)
            line = self.flow("next")[1]
            if n == 1:
                self.assertTrue(line.startswith("ASK architect "), line)
                self.assertIn("combined regression", self.flow("prompt")[1])
                self.answer("## Answer\nCover both calls on the same object.\n\nANSWER: GIVEN\n")
                line = self.flow("next")[1]
            self.assertTrue(line.startswith("BUILD "), line)
            self.finish(1)
            self.assertTrue(self.flow("next")[1].startswith("REVIEW"))
        self.answer(fail + "\n%s\n\n" % SECOND + base.PASS)
        self.assertIn("after 3 round", self.flow("next")[1])
        self.assertEqual(self.repo.log().count(",ASK-ARCHITECT-GIVEN"), 1)

    def test_identical_minor_findings_keep_both_reviewer_sources(self):
        self.to_review("strict", [("s1", [])], ("s1",))
        minor = "1. minor api.py (ticket 01) remove unused helper\n\nREVIEW: PASS\n"
        self.answer(minor + "\n%s\n\n" % SECOND + minor)
        self.assertTrue(self.flow("next")[1].startswith("DONE"))
        saved = self.repo.path("plans/f/followups.md").read_text()
        self.assertEqual(saved.count("remove unused helper"), 1)
        self.assertIn("s1 reviewer 1", saved)
        self.assertIn("s1 reviewer 2", saved)

    def test_the_round_limit_stops_the_run(self):
        """A story that has used every review round (3, the default) stops on its next failed review. The rounds
        are seeded rather than played: test_the_rounds_are_counted_per_story plays one round through."""
        self.to_review("light")
        with self.repo.path(".skywrights/state/flow-f.state").open("a", encoding="utf-8") as handle:
            handle.write("story_round.s1=3\n")
        self.answer(FAIL_02)
        out = self.flow("next")[1]
        self.assertTrue(out.startswith("STOP"), out)
        self.assertIn("user", out)

    def test_another_story_does_not_consume_the_active_review_limit(self):
        self.to_review("light")
        path = self.repo.path(".skywrights/state/flow-f.state")
        with path.open("a", encoding="utf-8") as handle:
            handle.write("checkpoint_round=3\nstory_round.s2=3\n")
        self.answer(FAIL_02)
        self.assertTrue(self.flow("next")[1].startswith("BUILD"))
        state = self.repo.state()
        self.assertEqual(state["story_round.s1"], "1")
        self.assertEqual(state["story_round.s2"], "3")

    def test_the_rounds_are_counted_per_story(self):
        self.to_review("light")
        self.answer(FAIL_02)
        self.flow("next")
        self.finish(2)
        self.advance(3)
        self.finish(3)
        self.flow("next")
        self.answer(base.PASS)
        self.flow("next")
        self.assertEqual(self.repo.state().get("checkpoint_round", ""), "")
        self.assertEqual(self.repo.state().get("story_review", ""), "")


if __name__ == "__main__":
    unittest.main()
