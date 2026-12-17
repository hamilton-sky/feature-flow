"""flow-status.py <feature> --clean (feature_flow/commands/clean.py): the brainstorm's spent files go once the plan exists;
the final page and the brainstorm stay, and without --yes it only lists."""

import io
import os
import sys
import tempfile
import unittest
from pathlib import Path

import helpers

sys.path.insert(0, str(helpers.ROOT))
from feature_flow.commands import clean  # the module under test, from this checkout


class Clean(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cwd = os.getcwd()
        os.chdir(self.tmp.name)
        self.state = Path(".feature-flow/state")
        (self.state / "brainstorm-csv-live").mkdir(parents=True)
        for name in ("brainstorm-csv.md", "brainstorm-csv.html", "brainstorm-csv.helpers", "brainstorm-csv-scout-1.txt",
                     "ask-csv-brainstorm.md", "brainstorm-other-scout-1.txt", "brainstorm-csv-live/index.html"):
            (self.state / name).write_text("x\n", encoding="utf-8")

    def tearDown(self):
        os.chdir(self.cwd)
        self.tmp.cleanup()

    def run_clean(self, *args):
        out, err = io.StringIO(), io.StringIO()
        return clean.main(["csv"] + list(args), out, err), out.getvalue(), err.getvalue()

    def test_cleanup_respects_exact_feature_and_only_removes_known_files(self):
        Path("plans/csv").mkdir(parents=True)
        others = ("brainstorm-csv-login-scout-1.txt", "ask-csv-login-brainstorm.md", "brainstorm-csv-notes.txt")
        for name in (*others, "brainstorm-csv-open-minded-2.txt"):
            (self.state / name).write_text("keep", encoding="utf-8")
        (self.state / "brainstorm-csv-web-2.txt").mkdir()
        for args in ((), ("--yes",)):
            rc, out, _ = self.run_clean(*args)
            self.assertEqual(rc, 0)
            self.assertIn("brainstorm-csv-open-minded-2.txt", out)
            for name in others:
                self.assertNotIn(name, out)
                self.assertEqual((self.state / name).read_text(), "keep")
            self.assertTrue((self.state / "brainstorm-csv-web-2.txt").is_dir())

    def test_it_waits_for_the_plan_then_lists_then_deletes(self):
        rc, _, err = self.run_clean()
        self.assertEqual(rc, 1)
        self.assertIn("no plan for csv yet", err)
        Path("plans/csv").mkdir(parents=True)
        rc, out, _ = self.run_clean()
        self.assertEqual(rc, 0)
        self.assertIn("would delete .feature-flow/state/brainstorm-csv-scout-1.txt\n", out)
        self.assertTrue((self.state / "brainstorm-csv.html").is_file())
        rc, out, _ = self.run_clean("--yes")
        self.assertEqual(sorted(p.name for p in self.state.iterdir()),
                         ["brainstorm-csv-live", "brainstorm-csv.md", "brainstorm-other-scout-1.txt"])
        self.assertEqual(self.run_clean("--yes")[1], "nothing to clean for csv\n")
        self.assertEqual(self.run_clean("--now")[0], 2)


if __name__ == "__main__":
    unittest.main()
