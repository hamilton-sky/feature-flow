"""Story 2: one builder builds a whole story and only quick checks run between its tickets."""

import unittest

from story_support import QUICK_BAD_FILE, StoryRun, story_plan

TWO_STORIES = story_plan({"s1": 3, "s2": 3})
DEPTHS = [("s1", "light"), ("s2", "light")]


class Story2Build(unittest.TestCase):
    def run_plan(self, spec=TWO_STORIES, depths=DEPTHS, **kw):
        return StoryRun(self, spec, depths, **kw)

    # With a plan of two stories, `next` hands out one `BUILD` line for the story's first ticket; the build prompt
    # names every ticket of the story in order; the log has `STORY-BUILD <name> <n>`.
    def test_a_story_is_one_build_line_whose_prompt_names_every_ticket_in_order(self):
        run = self.run_plan()
        out = run.next()
        self.assertTrue(out.startswith("BUILD %s 01 " % run.paths[1]), out)
        self.assertIn("STORY-BUILD s1 3", run.repo.log())
        prompt = run.flow("prompt")[1]
        at = [prompt.find(run.paths[n]) for n in (1, 2, 3)]
        self.assertTrue(all(i >= 0 for i in at), prompt)
        self.assertEqual(at, sorted(at))
        self.assertNotIn(run.paths[4], prompt)

    # After the builder commits each ticket separately and resolves it, `next` runs, for each ticket on its own
    # commits, Smoke, the ticket's quick check (log `GATE-QUICK`), the floor guard, the footprint check and test
    # first. No `GATE-FULL` is logged before the story's last ticket is judged.
    def test_each_ticket_gets_the_quick_checks_and_no_full_gate_before_the_last_is_judged(self):
        run = self.run_plan()
        run.next()
        run.built = {}
        for num in (1, 2, 3):
            run.finish(num)
        run.next()
        events = [text.split()[0] for _, text in run.log_events()]
        self.assertEqual(events.count("GATE-QUICK"), 3, events)
        self.assertEqual(events.count("GUARD-PASS"), 3, events)
        self.assertEqual(events.count("FOOTPRINT-PASS"), 3, events)
        if "GATE-FULL" in events:
            last_quick = max(i for i, e in enumerate(events) if e == "GATE-QUICK")
            self.assertGreater(events.index("GATE-FULL"), last_quick)

    # When the story is complete, the log has exactly one `GATE-FULL` for it and each ticket's Done when checks
    # run once.
    def test_a_complete_story_has_one_full_gate_and_one_done_when_run_per_ticket(self):
        run = self.run_plan()
        seen = run.drive(until=lambda seen, line: line.startswith("REVIEW"))
        self.assertTrue(seen[-1][2].startswith("REVIEW plans/f all "), seen)
        self.assertEqual(run.count("GATE-FULL"), 1)
        self.assertEqual([t for t, text in run.log_events() if text.startswith("DONEWHEN-PASS")],
                         ["01", "02", "03"])

    # ... A failure names the ticket it reopens: `next` hands out a `BUILD` line for that ticket and the ticket
    # file holds the findings.
    def test_a_red_full_gate_reopens_the_ticket_that_broke_it(self):
        run = self.run_plan()
        run.next()

        def hook(num, times):
            if num == 2 and times == 1:
                run.repo.path("w2/bad.txt").write_text("broken\n", encoding="utf-8")

        run.build_story(1, hook)
        out = run.next()
        self.assertTrue(out.startswith("BUILD %s 02 " % run.paths[2]), out)
        self.assertIn("STORY-BUILD s1 3", run.repo.log())
        text = run.ticket_file(2)
        self.assertIn("Status: open", text)
        self.assertIn("## Review findings", text)
        # The HEAD run plus the blame probes at earlier ticket ends all log GATE-FULL.
        self.assertGreaterEqual(run.count("GATE-FULL"), 1)

    # A ticket whose quick check fails goes back to its builder (`BUILD` for that ticket, findings in the ticket
    # under `## Review findings`) before any `GATE-FULL` of its story.
    def test_a_ticket_that_fails_its_quick_check_goes_back_before_the_full_gate(self):
        run = self.run_plan(quick=QUICK_BAD_FILE)
        run.next()

        def hook(num, times):
            bad = run.repo.path("quickbad.txt")
            if num == 2 and times == 1:
                bad.write_text("broken\n", encoding="utf-8")
            elif num == 3 and bad.exists():
                bad.unlink()

        run.build_story(1, hook)
        out = run.next()
        self.assertTrue(out.startswith("BUILD %s 02 " % run.paths[2]), out)
        self.assertIn("## Review findings", run.ticket_file(2))
        self.assertEqual(run.count("GATE-FULL"), 0)
        self.assertIn("STORY-BUILD s1 3", run.repo.log())

    # The bar: a plan with two stories builds each story in one BUILD and runs the full Test command once per story.
    def test_two_stories_are_two_builds_and_two_full_runs(self):
        run = self.run_plan()
        seen = run.drive()
        self.assertEqual(seen[-1][0], "DONE", seen)
        self.assertEqual([s[2].split()[2] for s in seen if s[0] == "BUILD"], ["01", "04"])
        log = run.repo.log()
        self.assertIn("STORY-BUILD s1 3", log)
        self.assertIn("STORY-BUILD s2 3", log)
        self.assertEqual(run.count("GATE-FULL"), 2)


if __name__ == "__main__":
    unittest.main()
