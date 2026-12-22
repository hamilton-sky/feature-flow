"""A ticket's footprint: the Touches line, when two footprints overlap, and flow-status --ready and --check."""

import os
import sys
import unittest

from helpers import ROOT, Repo

sys.path.insert(0, str(ROOT))
from skywrights.conductor import footprint  # the package under test, from this checkout
from skywrights.plan import status


class Touches(unittest.TestCase):
    def test_the_header_line_is_split_on_commas_and_spaces(self):
        text = "# T\n\nStatus: open\nTouches: `src/api/`, tests/test_api.py  ./docs/*.md\n\n## Touches: later/\n"
        self.assertEqual(footprint.touches(text), ["src/api/", "tests/test_api.py", "docs/*.md"])

    def test_quoted_footprints_preserve_spaces_and_commas(self):
        paths = footprint.touches('Touches: "./my app/", "a,b", src/')
        self.assertEqual(paths, ["my app/", "a,b", "src/"])
        self.assertTrue(footprint.touches_shared(paths, ["my app/files/"]))

    def test_no_line_is_none_and_a_line_below_a_heading_does_not_count(self):
        self.assertIsNone(footprint.touches("# T\n\nStatus: open\n\n## Notes\n\nTouches: a/\n"))
        self.assertEqual(footprint.touches("# T\nTouches: —\n"), [])


class Overlap(unittest.TestCase):
    def test_overlap_is_judged_on_the_part_before_a_wildcard(self):
        self.assertTrue(footprint.overlap("src/", "src/a.py"))
        self.assertTrue(footprint.overlap("src/*.py", "src/a/b.py"))
        self.assertTrue(footprint.overlap("*.md", "src/a.py"))  # could be anywhere
        self.assertFalse(footprint.overlap("src/a.py", "src/b.py"))
        self.assertFalse(footprint.overlap("src/a/", "src/b/"))
        self.assertFalse(footprint.overlap("a/", "ab/"))


class StatusReady(unittest.TestCase):
    def run_status(self, repo, mode):
        lines = []

        class Out:
            def write(self, text):
                lines.append(text)
        cwd = os.getcwd()
        os.chdir(str(repo.dir))
        try:
            code = status.run(["f", mode], Out(), Out())
        finally:
            os.chdir(cwd)
        return code, "".join(lines)

    def test_ready_lists_every_ready_ticket(self):
        repo = Repo(tickets=(("01-a", "A", "—"), ("02-b", "B", "—"), ("03-c", "C", "01")))
        self.addCleanup(repo.close)
        self.assertEqual(self.run_status(repo, "--ready"),
                         (0, "plans/f/tasks/01-a.md\nplans/f/tasks/02-b.md\n"))
        self.assertEqual(self.run_status(repo, "--next"), (0, "plans/f/tasks/01-a.md\n"))
        for slug in ("01-a", "02-b", "03-c"):
            repo.set_status("plans/f/tasks/%s.md" % slug, "resolved")
        self.assertEqual(self.run_status(repo, "--ready")[0], 10)

    def test_check_refuses_an_empty_touches_line(self):
        repo = Repo(tickets=(("01-a", "A", "—"),))
        self.addCleanup(repo.close)
        path = repo.path("plans/f/tasks/01-a.md")
        path.write_text(path.read_text(encoding="utf-8").replace("Test first: no\n", "Test first: no\nTouches: \n"),
                        encoding="utf-8")
        code, out = self.run_status(repo, "--check")
        self.assertNotEqual(code, 0)
        self.assertIn("Touches must name at least one path", out)


if __name__ == "__main__":
    unittest.main()
