"""A story lease advances one submitted ticket at a time. Only the conductor resolves it."""

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

from helpers import ROOT, Repo

PYTHON = '"%s"' % sys.executable
CHECK = "```check\n$ %s -c \"print('fine')\"\nprints fine\n```\n\n" % PYTHON
PASS = "fine\nREVIEW: PASS\n"
# Quick gets only the files the ticket changed: it fails when one of them is named quickbad
QUICK = ("%s -c \"import sys; sys.exit(1 if any('quickbad' in a for a in sys.argv[1:]) else 0)\" {changed:w*/*.txt}"
         % PYTHON)


def ticket(num, header, blocked):
    lines = ["# T%d\n" % num, "Type: task", "Status: open", "Blocked by: %s" % blocked, "Test first: no"] + header
    return "\n".join(lines) + "\n\nbody\n\n## Done when\n\n- x\n\n" + CHECK + "## Answer\n"


class StoryDrive(unittest.TestCase):
    def setup(self, spec, depths=(("s1", "light"), ("s2", "light")), chained=True, extra="", first=(), **env):
        """spec: [(story or None, extra header lines)], numbered from 1, each touching its own folder w<n>/."""
        repo = Repo(tickets=())
        self.addCleanup(repo.close)
        for folder in ("agents", "guides"):
            shutil.copytree(str(ROOT / folder), str(repo.path(folder)))
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.counts = Path(tmp.name) / "full-runs.txt"
        self.reply = Path(tmp.name) / "reply.txt"
        # red also where tests/red.txt is committed and w*/code.txt is not: the test of a Test first ticket
        test = ("%s -c \"import glob, sys; open(r'%s', 'a').write('x'); "
                "red = glob.glob('tests/red.txt') and not glob.glob('w*/code.txt'); "
                "red and print('AssertionError: red'); sys.exit(1 if glob.glob('w*/bad.txt') or red else 0)\"" % (PYTHON, self.counts))
        lines = ["# Commands: f\n", "Smoke: `%s -c \"pass\"`" % PYTHON, "Test: `%s`" % test, "Quick: `%s`" % QUICK,
                 "Sensitive: `src/auth/`"] + ["Story %s: %s" % depth for depth in depths]
        repo.path("plans/f/commands.md").write_text("\n".join(lines) + "\n" + extra, encoding="utf-8")
        self.paths, self.spec = {}, spec
        for num, (story, more) in enumerate(spec, 1):
            level = [] if any(line.startswith("Level:") for line in more) else ["Level: 2"]
            touches = [] if any(line.startswith("Touches:") for line in more) else ["Touches: w%d/" % num]
            header = (["Story: %s" % story] if story else []) + level + touches + list(more)
            blocked = "%02d" % (num - 1) if chained and num > 1 else "—"
            self.paths[num] = "plans/f/tasks/%02d-t%d.md" % (num, num)
            text = ticket(num, header, blocked)
            if num in first:
                text = text.replace("Test first: no", "Test first: yes")
            repo.path(self.paths[num]).write_text(text, encoding="utf-8")
        repo.commit("plan")
        self.repo = repo
        self.env = dict({"tickets_per_session": "99", "scouts": "off"}, **env)
        self.built = {}
        rc, out = repo.flow("start", **self.env)
        self.start = (rc, out)
        if rc == 0:
            self.env["session"] = out.split()[1]
        return repo

    def flow(self, *args):
        return self.repo.flow(*args, **self.env)

    def finish(self, num, name="x.txt", hook=None, handoff=None):
        """The builder finishes ticket num: a file in its folder, its Status, one commit of its own."""
        folder = self.repo.path("w%d" % num)
        folder.mkdir(parents=True, exist_ok=True)
        self.built[num] = self.built.get(num, 0) + 1
        (folder / name).write_text("x%d\n" % self.built[num], encoding="utf-8")
        if hook:
            hook(num, self.built[num])
        path = self.paths[num]
        if self.spec[num - 1][0]:
            self.assertIn("Status: claimed", self.repo.path(path).read_text(encoding="utf-8"))
            self.repo.set_status(path, "submitted")
        else:
            self.repo.set_status(path, "resolved")
        if handoff:
            with self.repo.path(self.paths[num]).open("a", encoding="utf-8") as out:
                out.write("\nHandoff: %s\n" % handoff)
        self.repo.commit("feat: %02d" % num)

    def advance(self, number):
        code, line = self.flow("next")
        self.assertEqual(code, 0, line)
        self.assertTrue(line.startswith("BUILD %s " % self.paths[number]), line)
        return line

    def drive(self, hook=None, until=None, limit=60):
        """Run to DONE or STOP, submitting one ticket per BUILD. Returns the lines."""
        seen = []
        for _ in range(limit):
            rc, line = self.flow("next")
            seen.append(line)
            word = line.split()[0] if line else ""
            if until and until(line):
                return seen
            if word in ("DONE", "STOP") or rc != 0:
                return seen
            if word == "BUILD":
                first = int(line.split()[2])
                self.finish(first, hook=hook)
                continue
            self.assertEqual(word, "REVIEW", line)
            self.reply.write_text(PASS, encoding="utf-8")
            self.assertEqual(self.flow("verdict", str(self.reply)), (0, "OK"))
        self.fail("no DONE after %d calls: %s" % (limit, seen))

    def events(self):
        return [line.split(",", 2)[2].split()[0] for line in self.repo.log().splitlines() if line.count(",") >= 2]

    def full_runs(self):
        return len(self.counts.read_text(encoding="utf-8")) if self.counts.exists() else 0

    def test_a_story_claim_lists_the_order_but_assigns_one_ticket(self):
        self.setup([("s1", []), ("s1", []), ("s1", []), ("s2", []), ("s2", []), ("s2", [])])
        rc, out = self.flow("next")
        self.assertTrue(out.startswith("BUILD %s 01 " % self.paths[1]), out)
        self.assertIn("STORY-BUILD s1 3", self.repo.log())
        prompt = self.flow("prompt")[1]
        at = [prompt.find(self.paths[n]) for n in (1, 2, 3)]
        self.assertTrue(all(i >= 0 for i in at), prompt)
        self.assertEqual(at, sorted(at))
        self.assertNotIn(self.paths[4], prompt)
        self.assertIn("claim for story s1", prompt)
        self.assertNotIn("a batch of", prompt)

    def test_a_fresh_builder_starts_at_the_first_open_ticket_and_reads_the_handoff_of_the_resolved_one(self):
        self.setup([("s1", []), ("s1", []), ("s1", [])])
        self.flow("next")
        self.finish(1, handoff="db table added")
        rc, out = self.flow("next")
        self.assertTrue(out.startswith("BUILD %s 02 " % self.paths[2]), out)
        prompt = self.flow("prompt")[1]
        self.assertIn("Handoff: db table added", prompt)
        self.assertIn("Story `s1`.", prompt)

    def test_the_last_ticket_of_a_story_built_alone_still_gets_the_handoff_lines(self):
        self.setup([("s1", []), ("s1", []), ("s1", []), ("s2", [])])
        self.flow("next")
        self.finish(1, handoff="db table added")
        self.advance(2)
        self.finish(2, handoff="api added")
        rc, out = self.flow("next")
        self.assertTrue(out.startswith("BUILD %s 03 " % self.paths[3]), out)
        prompt = self.flow("prompt")[1]
        self.assertLess(prompt.find("Handoff: db table added"), prompt.find("Handoff: api added"))
        self.assertIn("Handoff: db table added", prompt)

    def test_a_resolved_ticket_without_a_note_shows_no_handoff_note_and_a_story_with_none_resolved_adds_nothing(self):
        self.setup([("s1", []), ("s1", []), ("s1", [])])
        self.assertNotIn("Resolved tickets of this story", self.flow("prompt")[1])
        self.flow("next")
        self.finish(1)
        self.flow("next")
        prompt = self.flow("prompt")[1]
        self.assertIn("Resolved tickets of this story, with the note each left:", prompt)
        self.assertIn("no handoff note", prompt)

    def test_each_ticket_gets_its_own_quick_check_and_no_full_run_before_the_story_ends(self):
        self.setup([("s1", []), ("s1", []), ("s1", []), ("s2", []), ("s2", []), ("s2", [])])
        self.flow("next")
        for num in (1, 2, 3):
            if num > 1:
                self.advance(num)
            self.finish(num)
        rc, out = self.flow("next")
        self.assertTrue(out.startswith("REVIEW plans/f all "), out)
        events = self.events()
        self.assertEqual(events.count("GATE-QUICK"), 3, events)
        self.assertLess(max(i for i, e in enumerate(events) if e == "GATE-QUICK"), events.index("GATE-FULL"))
        self.assertEqual(events.count("GATE-FULL"), 1)
        self.assertEqual(events.count("DONEWHEN-PASS"), 3)
        self.assertEqual(self.full_runs(), 1)
        self.assertEqual(self.repo.porcelain(), "")
        self.assertEqual(self.repo.state().get("batch_restore", ""), "")

    def test_two_stories_are_two_claims_six_submissions_and_two_full_runs(self):
        self.setup([("s1", []), ("s1", []), ("s1", []), ("s2", []), ("s2", []), ("s2", [])])
        seen = self.drive()
        self.assertTrue(seen[-1].startswith("DONE"), seen)
        self.assertEqual([line.split()[2] for line in seen if line.startswith("BUILD")], ["01", "02", "03", "04", "05", "06"])
        self.assertEqual(self.events().count("STORY-CLAIM"), 2)
        log = self.repo.log()
        self.assertIn("STORY-BUILD s1 3", log)
        self.assertIn("STORY-BUILD s2 3", log)
        self.assertEqual(self.events().count("GATE-FULL"), 2)
        self.assertEqual(self.full_runs(), 2)

    def test_a_ticket_that_fails_its_quick_check_is_built_again_alone_before_the_full_run(self):
        self.setup([("s1", []), ("s1", []), ("s1", []), ("s2", []), ("s2", []), ("s2", [])])
        self.flow("next")
        self.finish(1)
        self.advance(2)
        self.finish(2, "quickbad.txt")
        rc, out = self.flow("next")
        self.assertTrue(out.startswith("BUILD %s 02 " % self.paths[2]), out)
        text = self.repo.path(self.paths[2]).read_text(encoding="utf-8")
        self.assertIn("Status: claimed", text)
        self.assertIn("## Review findings", text)
        self.assertEqual(self.events().count("GATE-FULL"), 0)
        self.assertEqual(self.full_runs(), 0)
        self.assertIn("Status: open", self.repo.path(self.paths[3]).read_text(encoding="utf-8"))
        self.repo.path("w2/quickbad.txt").unlink()
        self.finish(2)
        self.advance(3)
        self.finish(3)
        rc, out = self.flow("next")
        self.assertTrue(out.startswith("REVIEW plans/f all "), out)
        self.assertEqual(self.events().count("GATE-FULL"), 1)

    def test_a_red_full_run_reopens_the_ticket_whose_end_fails_it(self):
        self.setup([("s1", []), ("s1", []), ("s1", []), ("s2", []), ("s2", []), ("s2", [])])
        self.flow("next")
        self.finish(1)
        self.advance(2)
        self.finish(2, "bad.txt")
        self.advance(3)
        self.finish(3)
        rc, out = self.flow("next")
        self.assertTrue(out.startswith("BUILD %s 02 " % self.paths[2]), out)
        text = self.repo.path(self.paths[2]).read_text(encoding="utf-8")
        self.assertIn("Status: claimed", text)
        self.assertIn("## Review findings", text)
        self.assertIn("Status: resolved", self.repo.path(self.paths[1]).read_text(encoding="utf-8"))
        third = self.repo.path(self.paths[3]).read_text(encoding="utf-8")
        self.assertIn("Status: open", third)
        self.assertIn("ticket 02 failed", third)
        self.assertIn(self.paths[3], self.flow("prompt")[1])
        self.assertEqual(self.repo.state()["checkpoint_round"], "1")
        self.assertIn("CHECKPOINT-FAIL", self.events())

    def test_a_reopened_story_ticket_keeps_its_red_commit_and_skips_the_red_call(self):
        self.setup([("s1", []), ("s1", ["Touches: w2/, tests/"]), ("s1", []), ("s2", []), ("s2", []), ("s2", [])], first=(2,))
        self.flow("next")
        self.finish(1)
        self.advance(2)
        self.repo.path("tests").mkdir(exist_ok=True)
        self.repo.path("tests/red.txt").write_text("red\n", encoding="utf-8")
        self.repo.commit("test(f): 02 failing test")
        rc, out = self.flow("next")  # the engine saw the test fail: the fix call is out
        self.assertTrue(out.startswith("BUILD %s 02 " % self.paths[2]), out)
        self.finish(2, "bad.txt")
        self.advance(3)
        self.finish(3)
        rc, out = self.flow("next")
        self.assertTrue(out.startswith("BUILD %s 02 " % self.paths[2]), out)
        self.assertIn("TESTFIRST-PASS", self.events())

        def fix(num, count):
            if num == 2:
                self.repo.path("w2/bad.txt").unlink()
        self.finish(2, "code.txt", hook=fix)
        self.advance(3)
        self.finish(3)
        rc, out = self.flow("next")
        self.assertEqual(self.events().count("TESTFIRST-RED"), 1)
        self.assertNotIn("STOP", out.split()[0], out)

    def test_a_red_full_run_at_the_last_ticket_reopens_only_that_ticket(self):
        self.setup([("s1", []), ("s1", []), ("s1", []), ("s2", []), ("s2", []), ("s2", [])])
        self.flow("next")
        self.finish(1)
        self.advance(2)
        self.finish(2)
        self.advance(3)
        self.finish(3, "bad.txt")
        rc, out = self.flow("next")
        self.assertTrue(out.startswith("BUILD %s 03 " % self.paths[3]), out)
        for num, status in ((1, "resolved"), (2, "resolved"), (3, "claimed")):
            self.assertIn("Status: " + status, self.repo.path(self.paths[num]).read_text(encoding="utf-8"))

    def test_a_level_3_ticket_of_a_story_is_built_with_its_story_and_has_no_review_of_its_own(self):
        self.setup([("s1", []), ("s1", ["Level: 3"]), ("s1", []), ("s2", []), ("s2", []), ("s2", [])])
        rc, out = self.flow("next")
        self.assertTrue(out.startswith("BUILD %s 01 " % self.paths[1]), out)
        self.assertIn("STORY-BUILD s1 3", self.repo.log())
        prompt = self.flow("prompt")[1]
        at = [prompt.find(self.paths[n]) for n in (1, 2, 3)]
        self.assertTrue(all(i >= 0 for i in at), prompt)
        for num in (1, 2, 3):
            if num > 1:
                self.advance(num)
            self.finish(num)
        rc, out = self.flow("next")
        self.assertTrue(out.startswith("REVIEW plans/f all "), out)
        self.assertEqual(self.events().count("GATE-FULL"), 1)
        self.assertEqual(self.events().count("REVIEW-DEFERRED"), 3)

    def test_a_level_3_ticket_outside_a_story_is_still_built_alone(self):
        self.setup([("s1", []), ("s1", []), ("s1", []), (None, ["Level: 3"])], depths=[("s1", "light")])
        self.drive(until=lambda line: line.startswith("BUILD %s" % self.paths[4]))
        self.finish(4)
        rc, out = self.flow("next")
        self.assertTrue(out.startswith("REVIEW plans/f all "), out)  # no review of its own: the end review covers it
        self.assertEqual(self.repo.log().count("STORY-BUILD"), 1)

    def test_a_builder_stopping_mid_story_keeps_the_verified_prefix(self):
        self.setup([("s1", []), ("s1", []), ("s1", []), ("s2", []), ("s2", []), ("s2", [])])
        self.flow("next")
        self.finish(1)
        rc, out = self.flow("next")
        self.assertTrue(out.startswith("BUILD %s 02 " % self.paths[2]), out)
        self.assertEqual(self.repo.log().count("STORY-BUILD"), 1)
        self.assertEqual(self.repo.state()["story_lane.s1"], "0")
        self.advance(2)
        self.assertIn("TICKET-INTERRUPTED s1", self.repo.log())
        self.assertIn("Status: resolved", self.repo.path(self.paths[1]).read_text())
        self.assertIn("Status: open", self.repo.path(self.paths[3]).read_text())
        self.finish(2)
        self.advance(3)
        self.finish(3)
        rc, out = self.flow("next")
        self.assertTrue(out.startswith("REVIEW plans/f all "), out)
        self.assertEqual(self.events().count("GATE-FULL"), 1)

    def test_a_plan_without_a_story_line_logs_no_story_build(self):
        self.setup([(None, []), (None, []), (None, [])], depths=())
        seen = self.drive()
        self.assertTrue(seen[-1].startswith("DONE"), seen)
        self.assertNotIn("STORY-BUILD", self.repo.log())
        self.assertEqual([line.split()[2] for line in seen if line.startswith("BUILD")], ["01", "02", "03"])

    def test_lanes_and_relay_stop_a_plan_with_stories(self):
        spec = [("s1", []), ("s1", []), ("s1", [])]
        self.setup(spec, depths=(("s1", "light"),), lanes="2")
        self.assertNotEqual(self.start[0], 0)
        self.assertIn("lanes", self.start[1])
        self.setup(spec, depths=(("s1", "light"),), extra="Lanes: 2\n")
        self.assertNotEqual(self.start[0], 0)
        self.assertIn("Lanes:", self.start[1])
        self.setup(spec, depths=(("s1", "light"),), relay="1")
        self.assertNotEqual(self.start[0], 0)
        self.assertIn("relay", self.start[1])

    def test_lanes_auto_takes_one_lane_with_stories(self):
        self.setup([("s1", []), ("s1", []), ("s1", [])], depths=(("s1", "light"),), chained=False,
                   extra="Lanes: auto\n")
        self.assertEqual(self.start[0], 0, self.start[1])
        rc, out = self.flow("next")
        self.assertTrue(out.startswith("BUILD %s 01 " % self.paths[1]), out)
        self.assertNotIn("LANES-AUTO", self.repo.log())
        self.assertIn("STORY-BUILD s1 3", self.repo.log())


if __name__ == "__main__":
    unittest.main()
