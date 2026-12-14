"""Story 6: a flow-edit ticket is not level 3 by itself."""

import shutil
import unittest

from story_support import CHECK, PYTHON, ROOT, Repo, ticket_text

T1 = "plans/f/tasks/01-a.md"


class Story6Level(unittest.TestCase):
    def built(self, header, sensitive="", name="work.txt"):
        """A one-ticket plan, built with one commit touching `name`; returns the repo after `next` judged it."""
        repo = Repo(tickets=())
        self.addCleanup(repo.close)
        for folder in ("agents", "guides"):
            shutil.copytree(str(ROOT / folder), str(repo.path(folder)))
        commands = "# Commands: f\n\nSmoke: `%s -c \"pass\"`\n" % PYTHON
        if sensitive:
            commands += "Sensitive: `%s`\n" % sensitive
        repo.path("plans/f/commands.md").write_text(commands, encoding="utf-8")
        repo.path(T1).write_text(ticket_text(1, header, "—"), encoding="utf-8")
        repo.commit("plan")
        rc, out = repo.flow("next")
        self.assertTrue(out.startswith("BUILD"), out)
        repo.path(name).parent.mkdir(parents=True, exist_ok=True)
        repo.path(name).write_text("x\n", encoding="utf-8")
        repo.set_status(T1, "resolved")
        repo.commit("feat: work")
        rc, out = repo.flow("next")
        self.assertTrue(out.startswith("REVIEW "), out)
        return repo

    # A ticket with `Floor: allow flow-edit` and `Level: 2`, whose diff touches no `Sensitive:` path, stays level 2
    # (the log has `LEVEL-2`, not `LEVEL-3`).
    def test_a_flow_edit_ticket_with_no_sensitive_path_stays_level_2(self):
        repo = self.built(["Level: 2", "Floor: allow flow-edit"], sensitive="src/auth/")
        self.assertIn("LEVEL-2", repo.log())
        self.assertNotIn("LEVEL-3", repo.log())
        self.assertEqual(repo.state()["level"], "2")

    # The same ticket whose diff touches a path on `commands.md`'s `Sensitive:` line is level 3.
    def test_the_same_ticket_touching_a_sensitive_path_is_level_3_and_the_one_not_touching_it_is_not(self):
        low = self.built(["Level: 2", "Floor: allow flow-edit"], sensitive="src/auth/", name="src/other.py")
        self.assertEqual(low.state()["level"], "2")
        high = self.built(["Level: 2", "Floor: allow flow-edit"], sensitive="src/auth/", name="src/auth/login.py")
        self.assertEqual(high.state()["level"], "3")
        self.assertIn("LEVEL-3", high.log())


if __name__ == "__main__":
    unittest.main()
