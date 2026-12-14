"""Story 5: the gate does not repeat a full run on an unchanged tree.

Driven through the conductor in a throwaway repo, reading its lines and the run log. The plan has an Acceptance line,
so a tester runs; a test the product owner rules wrong goes back to a tester, whose commit changes only the
acceptance folder. The tester's gate then runs the full Test command at the commit the checkpoint's gate also meets.
The Test command appends a line to a file outside the repo each time it really runs."""

import re
import tempfile
import unittest
from pathlib import Path

from story_support import PASS, PYTHON, StoryRun, story_plan

TEST_FILE = "plans/f/acceptance/check.py"
WRONG = "import sys\nsys.exit(0 if open('w1/x.txt').read().strip() == 'zz' else 1)\n"
RIGHT = "import sys\nsys.exit(0 if open('w1/x.txt').read().strip() == 'x0' else 1)\n"
FIX = "plans/f/tasks/03-acceptance-fixes-1.md"
RULING = "## Answer\n\nthe spec says x0.\n\nRULING: TEST WRONG\n\nANSWER: GIVEN\n"


class Story5Skip(unittest.TestCase):
    def counted_run(self, spec, depths, accept=True):
        """A StoryRun whose Test command counts its real runs in self.counter, started after that edit."""
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.counter = Path(tmp.name) / "runs.txt"
        extra = "Acceptance: `%s %s`\n" % (PYTHON, TEST_FILE) if accept else ""
        run = StoryRun(self, spec, depths, extra_commands=extra, start=False)
        path = run.repo.path("plans/f/commands.md")
        text = path.read_text(encoding="utf-8")
        counting = ("%s -c \"import glob,sys; open('%s','a').write('x\\n'); sys.exit(1 if glob.glob('w*/bad.txt') "
                    "else 0)\"" % (PYTHON, self.counter.as_posix()))
        lines = ["Test: `%s`" % counting if line.startswith("Test:") else line for line in text.split("\n")]
        path.write_text("\n".join(lines), encoding="utf-8")
        run.repo.commit("count the full runs")
        rc, out = run.repo.flow("start", **run.env)
        self.assertEqual(rc, 0, out)
        run.env["FLOW_SESSION"] = out.split()[1]
        run.built = {}
        return run

    def runs(self):
        return len(self.counter.read_text(encoding="utf-8").split()) if self.counter.exists() else 0

    def write_tests(self, run, text, message):
        path = run.repo.path(TEST_FILE)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        run.repo.commit(message)

    def drive_to_the_tester_fix(self):
        """The run up to the second tester: a story built and reviewed, an acceptance failure, a fix ticket whose
        builder asked the product owner, who ruled the test wrong, the fix ticket resolved. Returns the run and the
        number of log events seen so far."""
        run = self.counted_run(story_plan({"s1": 2}), [("s1", "light")])
        self.assertTrue(run.next().startswith("TEST plans/f "))
        self.write_tests(run, WRONG, "test(f): acceptance tests")
        self.assertTrue(run.next().startswith("BUILD "))
        run.build_story(1)
        line = run.next()
        self.assertTrue(line.startswith("REVIEW plans/f all "), line)
        self.assertEqual(run.reply_for(line, None), (0, "OK"))
        line = run.next()
        self.assertTrue(line.startswith("BUILD %s 03 " % FIX), line)
        with open(str(run.repo.path(FIX)), "a", encoding="utf-8") as handle:
            handle.write("\n## Ask: po\n\nthe test wants zz, the spec says x0.\n")
        run.repo.commit("ask")
        self.assertEqual(run.next().split()[:2], ["ASK", "po"])
        self.assertEqual(run.reply_for("ASK po", RULING), (0, "OK"))
        self.assertTrue(run.next().startswith("BUILD %s 03 " % FIX))
        run.repo.set_status(FIX, "resolved")
        run.repo.commit("feat: nothing to fix in the code")
        line = run.next()
        self.assertTrue(line.startswith("TEST plans/f "), line)
        return run

    def finish_the_tester_fix(self, run):
        """The tester commits the fixed test; the next call runs the tester's gate and the checkpoint's gate at
        that one commit. Returns the line it prints."""
        self.write_tests(run, RIGHT, "test(f): acceptance tests changed as the product owner ruled")
        return run.next()

    def events_after(self, run, word):
        events = [text for _, text in run.log_events()]
        return events[max(i for i, e in enumerate(events) if e.split()[0] == word) + 1:]

    # A full gate run at a commit with a clean tree, when the last green full run was at the same commit, with the
    # same `commands.md` and the same changed-file set, is skipped. The log has `GATE-SKIP-UNCHANGED <12 characters
    # of the commit>` and no `GATE-FULL` for it.
    def test_a_second_full_run_at_the_same_clean_commit_is_skipped_and_logged(self):
        run = self.drive_to_the_tester_fix()
        self.finish_the_tester_fix(run)
        head = run.repo.head()
        after = self.events_after(run, "TEST-WRITTEN")
        tail = after[after.index("RULING-TEST"):] if "RULING-TEST" in after else after
        skips = [e for e in tail if e.startswith("GATE-SKIP-UNCHANGED")]
        self.assertEqual(skips, ["GATE-SKIP-UNCHANGED " + head[:12]], tail)
        self.assertRegex(skips[0], r"^GATE-SKIP-UNCHANGED [0-9a-f]{12}$")
        # the tester's gate ran the suite (one GATE-FULL after TEST-REWORK/TEST start); the checkpoint's did not
        after_fix = self.events_after(run, "RULING-TEST")
        start = max(i for i, e in enumerate(after_fix) if e == "TEST")
        self.assertEqual([e for e in after_fix[start:] if e == "GATE-FULL"], ["GATE-FULL"], after_fix[start:])
        self.assertLess(after_fix.index("TEST-FIXED"), after_fix.index(skips[0], start))

    # ... and a reviewer's gate note still says the whole Test command passed at that commit.
    def test_the_reviewers_gate_note_still_says_the_whole_test_command_passed_at_that_commit(self):
        run = self.drive_to_the_tester_fix()
        line = self.finish_the_tester_fix(run)
        self.assertTrue(line.startswith("REVIEW plans/f all "), line)
        self.assertIn("GATE-SKIP-UNCHANGED " + run.repo.head()[:12], run.repo.log())
        prompt = run.flow("prompt")[1]
        note = re.search(r"the conductor's gate ran the whole Test command.*", prompt)
        self.assertIsNotNone(note, "no gate note in the reviewer's prompt")
        self.assertIn("at commit %s and it passed" % run.repo.head()[:12], note.group(0))

    # The tester's gate and the checkpoint's gate, run at one commit, are one suite, not two.
    def test_the_testers_gate_and_the_checkpoints_gate_at_one_commit_run_the_suite_once(self):
        run = self.drive_to_the_tester_fix()
        before = self.runs()
        self.finish_the_tester_fix(run)
        self.assertIn("TEST-FIXED", run.repo.log())
        self.assertEqual(self.runs() - before, 1)

    # A new commit ... makes the next full run happen.
    def test_a_new_commit_in_between_makes_the_next_full_run_happen(self):
        run = self.drive_to_the_tester_fix()
        log = [text for _, text in run.log_events()]
        # the story's checkpoint gate and, after the fix ticket's commit, the fix ticket's checkpoint gate
        self.assertEqual(log.count("GATE-FULL"), 3, log)  # tester, story checkpoint, fix ticket's checkpoint
        self.assertEqual([e for e in log if e.startswith("GATE-SKIP-UNCHANGED")], [], log)
        self.assertEqual(self.runs(), 3)

    # ... a failed run in between ... makes the next full run happen.
    def test_a_failed_full_run_in_between_makes_the_next_full_run_happen(self):
        run = self.counted_run(story_plan({"s1": 3}), [("s1", "light")], accept=False)
        run.next()

        def red(num, times):
            if num == 2 and times == 1:
                run.repo.path("w2/bad.txt").write_text("broken\n", encoding="utf-8")

        run.build_story(1, red)
        out = run.next()
        self.assertTrue(out.startswith("BUILD %s 02 " % run.paths[2]), out)
        red_runs = run.count("GATE-FULL")  # the story's gate and the search for the ticket that broke it
        self.assertGreaterEqual(red_runs, 1)
        run.repo.path("w2/bad.txt").unlink()
        run.repo.git("add", "-A")
        run.repo.set_status(run.paths[2], "resolved")
        run.repo.commit("fix: 02")
        line = run.next()
        self.assertTrue(line.startswith("REVIEW plans/f all "), line)
        self.assertGreater(run.count("GATE-FULL"), red_runs)
        self.assertEqual(run.count("GATE-SKIP-UNCHANGED"), 0)
        self.assertEqual(self.runs(), run.count("GATE-FULL"))

    # A dirty tree makes the next full run happen: with uncommitted work in the tree, no full run is skipped as
    # unchanged.
    def test_a_dirty_tree_is_never_skipped_as_unchanged(self):
        run = self.drive_to_the_tester_fix()
        self.write_tests(run, RIGHT, "test(f): acceptance tests changed as the product owner ruled")
        run.repo.path("untracked.txt").write_text("dirty\n", encoding="utf-8")
        run.next()
        self.assertEqual(run.count("GATE-SKIP-UNCHANGED"), 0)
        self.assertEqual(self.runs(), run.count("GATE-FULL"))


if __name__ == "__main__":
    unittest.main()
