"""Edge cases of the feature `stories` (spec.md, Edge cases). The rows that a story's own file covers are there:
level 3 in a story, `none`, five failed reviews (Story 3); Quick with no matching file (Story 4)."""

import unittest

from story_support import StoryRun, story_plan

THREE = story_plan({"s1": 3})


class EdgeCases(unittest.TestCase):
    # Builder stops before the story's last ticket: the unbuilt tickets are built alone, one BUILD each; the story
    # still ends once all are resolved.
    def test_a_builder_that_stops_early_leaves_one_build_per_unbuilt_ticket_and_the_story_still_ends(self):
        run = StoryRun(self, THREE, [("s1", "light")])
        out = run.next()
        self.assertTrue(out.startswith("BUILD %s 01 " % run.paths[1]), out)
        self.assertIn("STORY-BUILD s1 3", run.repo.log())
        run.built = {}
        run.finish(1)
        out = run.next()
        self.assertTrue(out.startswith("BUILD %s 02 " % run.paths[2]), out)
        run.finish(2)
        out = run.next()
        self.assertTrue(out.startswith("BUILD %s 03 " % run.paths[3]), out)
        run.finish(3)
        out = run.next()
        self.assertTrue(out.startswith("REVIEW plans/f all "), out)
        self.assertEqual(run.count("STORY-BUILD"), 1)
        self.assertEqual(run.count("GATE-FULL"), 1)

    # Story has one open ticket left (a reopened one): built as one ticket; the story end runs again.
    def test_a_reopened_ticket_is_built_as_one_ticket_and_the_story_end_runs_again(self):
        run = StoryRun(self, THREE, [("s1", "light")])
        seen = run.drive(until=lambda seen, line: line.startswith("REVIEW"))
        self.assertTrue(seen[-1][2].startswith("REVIEW plans/f all "), seen[-1][2])
        fail = "FEATURE\n1. major x.py (ticket 02): wrong - fix it\n\nREVIEW: FAIL\n"
        self.assertEqual(run.reply_for(seen[-1][2], fail), (0, "OK"))
        out = run.next()
        self.assertTrue(out.startswith("BUILD %s 02 " % run.paths[2]), out)
        prompt = run.flow("prompt")[1]
        self.assertNotIn(run.paths[3], prompt)
        self.assertNotIn(run.paths[1], prompt)
        run.build_story(2)
        self.assertTrue(run.next().startswith("REVIEW plans/f all "))
        self.assertEqual(run.count("GATE-FULL"), 2)

    def stops_for(self, setting, **kw):
        run = StoryRun(self, story_plan({"s1": 3, "s2": 3}), [("s1", "light"), ("s2", "light")], **kw)
        outs = [run.start_out]
        if run.start_rc == 0:
            outs.append(run.next())
        text = "\n".join(outs)
        self.assertIn(setting, text)
        self.assertFalse([l for l in text.splitlines() if l.startswith("BUILD")], text)
        self.assertNotIn("STORY-BUILD", run.repo.log())

    # Plan has stories and `FLOW_LANES` above 1, a `Lanes:` number above 1, or `FLOW_RELAY=1`: the run stops with
    # a message naming the setting.
    def test_flow_lanes_above_1_stops_the_run_naming_the_setting(self):
        self.stops_for("FLOW_LANES", env={"FLOW_LANES": "2"})

    def test_a_lanes_number_above_1_stops_the_run_naming_the_setting(self):
        self.stops_for("Lanes", extra_commands="Lanes: 2\n")

    def test_flow_relay_stops_the_run_naming_the_setting(self):
        self.stops_for("FLOW_RELAY", env={"FLOW_RELAY": "1"})

    # `Lanes: auto` takes one lane.
    def test_lanes_auto_takes_one_lane_and_builds_the_story(self):
        run = StoryRun(self, story_plan({"s1": 3}), [("s1", "light")], extra_commands="Lanes: auto\n")
        out = run.next()
        self.assertTrue(out.startswith("BUILD %s 01 " % run.paths[1]), out)
        self.assertIn("STORY-BUILD s1 3", run.repo.log())

    # Ticket outside any story in a plan with stories: checks as in a checkpointed plan; its review waits for the
    # end of the run.
    def test_a_ticket_outside_any_story_has_its_review_deferred_to_the_end_of_the_run(self):
        spec = story_plan({"s1": 3}) + [(None, [])]
        run = StoryRun(self, spec, [("s1", "light")])
        seen = run.drive()
        self.assertEqual(seen[-1][0], "DONE", seen)
        self.assertIn("STORY-DONE s1 light", run.repo.log())
        reviews = [s[1] for s in seen if s[0] == "REVIEW"]
        self.assertNotIn("04", reviews, seen)  # no review of its own: it waits for the end of the run
        self.assertEqual(seen[-2][:2], ("REVIEW", "all"), seen)
        self.assertIn(("04", "REVIEW-DEFERRED"), run.log_events())


if __name__ == "__main__":
    unittest.main()
