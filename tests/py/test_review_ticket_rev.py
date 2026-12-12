"""Reviewers read the ticket the conductor checks: after a plan repair that keeps the ticket's start, the review
prompts point `git show` at the repaired plan (`<ticket-rev>`), while the diff range still starts at the base.
"""

import re
import shutil
import sys
import unittest

from helpers import ROOT, Repo

PYTHON = '"%s"' % sys.executable
CHECK = "```check\n$ %s -c \"print('fine')\"\nprints fine\n```\n\n" % PYTHON
T1 = "plans/f/tasks/01-t.md"
T2 = "plans/f/tasks/02-u.md"
DROP_ANSWER = "| awk '/^## /{answer = /^## Answer/} !answer'"


def ticket(title, blocked, level=2, answer=""):
    return ("# %s\n\nType: task\nStatus: open\nBlocked by: %s\nTest first: no\nLevel: %d\n\nbody\n\n"
            "## Done when\n\n- x\n\n%s## Answer\n%s" % (title, blocked, level, CHECK, answer))


def shown_at(prompt):
    """The revisions the prompt's `git show "<rev>:$TICKET"` lines read the ticket at."""
    return re.findall(r'git show "([0-9a-f]{40}):\$TICKET"', prompt)


class TicketRevision(unittest.TestCase):
    def setup(self, **env):
        repo = Repo(tickets=())
        self.addCleanup(repo.close)
        env = dict({"FLOW_TICKETS_PER_SESSION": "99", "FLOW_SCOUTS": "off"}, **env)
        for folder in ("agents", "guides"):
            shutil.copytree(str(ROOT / folder), str(repo.path(folder)))
        repo.path("plans/f/commands.md").write_text(
            "# Commands: f\n\nSmoke: `%s -c \"pass\"`\nTest: `%s -c \"pass\"`\n" % (PYTHON, PYTHON), encoding="utf-8")
        level = 1 if env.get("FLOW_FAST") else 2
        repo.path(T1).write_text(ticket("T1", "—", level), encoding="utf-8")
        repo.path(T2).write_text(ticket("T2", "01", level), encoding="utf-8")
        repo.commit("plan")
        rc, out = repo.flow("start", **env)
        self.assertEqual(rc, 0, out)
        env["FLOW_SESSION"] = out.split()[1]
        env.pop("FLOW_FAST", None)  # the run keeps it; later calls do not pass it
        self.repo, self.env = repo, env
        return repo

    def flow(self, *args):
        return self.repo.flow(*args, **self.env)

    def repair_with_code_kept(self):
        """Hand out ticket 01, commit half its work, then repair its text, with the Answer the stopped attempt left
        in it. Returns the ticket's start, which the repair keeps."""
        rc, out = self.flow("next")
        self.assertTrue(out.startswith("BUILD %s" % T1), out)
        start = out.split()[3]
        self.assertEqual(self.flow("replan-prompt", "repair")[0], 0)
        self.repo.path("work.txt").write_text("half done\n", encoding="utf-8")
        self.repo.commit("feat: half")
        self.repo.path(T1).write_text(ticket("T1 as the repair left it", "—", 1 if self.fast else 2,
                                             "\nThe stopped attempt's claim.\n"), encoding="utf-8")
        self.repo.commit("plan(f): repair the plan")
        rc, out = self.flow("next")
        self.assertEqual((rc, out.split()[:4]), (0, ["BUILD", T1, "01", start]), out)
        self.assertIn("REPAIR-KEPT-START", self.repo.log())
        return start

    def until(self, word):
        """Resolve every BUILD until the conductor hands out a line starting with word; returns that line."""
        while True:
            rc, out = self.flow("next")
            self.assertEqual(rc, 0, out)
            if out.startswith(word):
                return out
            self.assertTrue(out.startswith("BUILD"), out)
            self.repo.resolve(out.split()[1])

    def test_a_ticket_review_reads_the_ticket_at_its_base_when_nothing_was_repaired(self):
        self.fast = False
        repo = self.setup()
        start = self.until("BUILD").split()[3]
        repo.resolve(T1)
        self.assertTrue(self.until("REVIEW").startswith("REVIEW %s" % T1))
        prompt = self.flow("prompt")[1]
        self.assertEqual(set(shown_at(prompt)), {start}, prompt)
        self.assertIn(DROP_ANSWER, prompt)

    def test_a_ticket_review_after_a_repair_reads_the_repaired_ticket_and_diffs_from_the_start(self):
        self.fast = False
        repo = self.setup()
        start = self.repair_with_code_kept()
        repaired = repo.state()["plan_sha"]
        self.assertNotEqual(repaired, start)
        repo.resolve(T1)
        self.assertTrue(self.until("REVIEW").startswith("REVIEW %s" % T1))
        prompt = self.flow("prompt")[1]
        self.assertEqual(set(shown_at(prompt)), {repaired}, prompt)  # the text the conductor checks
        self.assertIn(DROP_ANSWER, prompt)  # the stopped attempt's Answer stays out
        self.assertIn('git diff --stat "%s..$END"' % start, prompt)  # the work still counts from its start
        self.assertIn('git log --format=%%H "%s..HEAD"' % start, prompt)
        self.assertIn("T1 as the repair left it", repo.git("show", "%s:%s" % (repaired, T1)))

    def test_the_feature_review_reads_the_tickets_at_the_repaired_plan(self):
        self.fast = True
        repo = self.setup(FLOW_FAST="1")
        start = self.repair_with_code_kept()
        approved = repo.state()["specialty_sha"]  # moved to the repair when it was accepted
        self.assertNotEqual(approved, start)
        self.assertIn("T1 as the repair left it", repo.git("show", "%s:%s" % (approved, T1)))
        repo.resolve(T1)
        self.assertEqual(self.until("REVIEW"), "REVIEW plans/f all %s" % start)
        prompt = self.flow("prompt")[1]
        self.assertIn("(feature pass), from commit `%s` to HEAD" % start, prompt)
        self.assertEqual(set(shown_at(prompt)), {approved}, prompt)
        self.assertIn(DROP_ANSWER, prompt)
        self.assertIn('git diff --stat "%s..HEAD"' % start, prompt)

    def test_the_feature_review_reads_the_tickets_at_its_base_when_nothing_was_repaired(self):
        self.fast = True
        repo = self.setup(FLOW_FAST="1")
        line = self.until("REVIEW")
        base = line.split()[3]
        self.assertEqual(line, "REVIEW plans/f all %s" % base)
        self.assertEqual(set(shown_at(self.flow("prompt")[1])), {base})


if __name__ == "__main__":
    unittest.main()
