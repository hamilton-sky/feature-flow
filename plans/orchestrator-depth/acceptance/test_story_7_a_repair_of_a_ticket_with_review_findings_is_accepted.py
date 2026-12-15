"""Story 7: `repair-check` and the committed-repair check read a ticket as resolved only by its own `Status:` line."""

import shutil
import sys
import unittest

from _story_case import PYTHON, ROOT, Repo


def ticket(title, status, touches, tail=""):
    return ("# %s\n\nType: task\nStatus: %s\nBlocked by: —\nTest first: no\nLevel: 2\nTouches: %s\n\nbody\n\n"
            "## Done when\n\n- x\n\n```check\n$ %s -c \"print('fine')\"\nprints fine\n```\n\n## Answer\n%s"
            % (title, status, touches, PYTHON, tail))


FINDINGS = ("\n## Review findings\n\n### Round 1\n\n1. major src/a.py (ticket 02): wrong - fix it\n\n"
            "STATUS: done\nEVIDENCE: read the diff\nREVIEW: FAIL\n")


class ARepairOfATicketWithReviewFindingsIsAccepted(unittest.TestCase):
    def setUp(self):
        self.repo = Repo(tickets=())
        self.addCleanup(self.repo.close)
        self.repo.path("src").mkdir()
        for name in ("a.py", "b.py"):
            self.repo.path("src/" + name).write_text("x = 1\n", encoding="utf-8")
        tasks = self.repo.path("plans/f/tasks")
        (tasks / "01-done.md").write_text(ticket("Done", "resolved", "`src/a.py`", "Done.\n"), encoding="utf-8")
        (tasks / "02-repair.md").write_text(ticket("Repair me", "open", "`src/a.py`", FINDINGS), encoding="utf-8")
        self.repo.path("plans/f/commands.md").write_text("# Commands: f\n\nTest: `%s -c \"pass\"`\n" % PYTHON,
                                                         encoding="utf-8")
        self.repo.commit("plan")
        shutil.copy(str(ROOT / "scripts" / "flow-status.py"), str(self.repo.path("scripts")))
        for folder in ("agents", "guides"):
            shutil.copytree(str(ROOT / folder), str(self.repo.path(folder)))
        self.repo.path(".gitignore").write_text("__pycache__/\n", encoding="utf-8")
        self.repo.commit("layout")
        rc, out = self.repo.flow("next")
        self.assertTrue(out.startswith("BUILD plans/f/tasks/02-repair.md 02 "), out)
        rc, out = self.repo.flow("replan-prompt", "repair")
        self.assertEqual(rc, 0, out)

    def widen_02(self):
        path = self.repo.path("plans/f/tasks/02-repair.md")
        path.write_text(path.read_text(encoding="utf-8").replace("Touches: `src/a.py`",
                                                                  "Touches: `src/a.py`, `src/b.py`"),
                        encoding="utf-8")

    # `repair-check` and the committed-repair check treat a ticket as resolved only by its own `Status:` header
    # line (the first `Status:` line in its first 20 lines), so a `## Review findings` section with `STATUS: done`
    # in it does not make an open ticket count as resolved (and so does not refuse the repair).
    def test_repair_check_accepts_a_repair_of_an_open_ticket_whose_findings_hold_a_status_done_line(self):
        self.widen_02()
        rc, out = self.repo.flow("repair-check")
        self.assertEqual(rc, 0, out)
        self.assertTrue(out.startswith("OK repair check of f"), out)
        self.assertNotIn("resolved ticket changed", out)

    def test_the_committed_repair_is_accepted_and_the_run_goes_on_with_the_ticket(self):
        self.widen_02()
        self.repo.commit("plan(f): repair the plan")
        rc, out = self.repo.flow("next")
        self.assertEqual(rc, 0, out)
        self.assertTrue(out.startswith("BUILD plans/f/tasks/02-repair.md 02 "), out)

    # A ticket that is resolved by its header is still refused when the repair changes it.
    def test_a_ticket_resolved_by_its_header_is_still_refused_when_the_repair_changes_it(self):
        self.widen_02()
        path = self.repo.path("plans/f/tasks/01-done.md")
        path.write_text(path.read_text(encoding="utf-8").replace("Done.\n", "Done, and changed.\n"),
                        encoding="utf-8")
        rc, out = self.repo.flow("repair-check")
        self.assertTrue(out.startswith("BLOCKED"), out)
        self.assertIn("resolved ticket changed: plans/f/tasks/01-done.md", out)
        self.repo.git("checkout", "--", "plans/f/tasks/01-done.md")  # put it back: only the open ticket is changed
        rc, out = self.repo.flow("repair-check")
        self.assertEqual(rc, 0, out)
        self.assertTrue(out.startswith("OK repair check of f"), out)


if __name__ == "__main__":
    unittest.main()
