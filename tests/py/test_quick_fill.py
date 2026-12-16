"""feature_flow.verify.quick.fill: a Quick command with {changed} and {changed:GLOB} placeholders."""

import os
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import helpers

sys.path.insert(0, str(helpers.ROOT))
from feature_flow.verify import quick  # the package under test, from this checkout


class Fill(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.here = os.getcwd()
        os.chdir(self.tmp.name)
        self.addCleanup(os.chdir, self.here)

    def test_nested_commands_get_local_paths_and_globs_use_repo_paths(self):
        subprocess.run(["git", "init", "-q"], check=True)
        self.files("app/a", "service/b")
        changed = ["app/a", "service/b", "app/deleted"]
        self.assertEqual(quick.fill("check {changed:app/*} {changed:service/*}", changed, root="app"),
                         "check a ../service/b")
        self.assertEqual(quick.fill("check {changed}", changed, root="app"), "check a ../service/b")

    def files(self, *names):
        for name in names:
            Path(name).parent.mkdir(parents=True, exist_ok=True)
            Path(name).write_text("x\n", encoding="utf-8")

    def test_a_command_without_a_placeholder_is_unchanged(self):
        self.assertEqual(quick.fill("make check", ["a.py"]), "make check")
        self.assertEqual(quick.fill("make check", None), "make check")

    def test_changed_is_every_path_space_separated(self):
        self.files("a.py", "b/c.py")
        self.assertEqual(quick.fill("run {changed}", ["a.py", "b/c.py"]), "run a.py b/c.py")

    def test_a_glob_keeps_the_matching_paths_and_star_crosses_folders(self):
        self.files("tests/py/test_a.py", "src/x.py", "tests/deep/test_b.py")
        got = quick.fill("run {changed:tests/*test_*.py}", ["tests/py/test_a.py", "src/x.py", "tests/deep/test_b.py"])
        self.assertEqual(got, "run tests/py/test_a.py tests/deep/test_b.py")

    def test_no_match_gives_none(self):
        self.files("src/x.py")
        self.assertIsNone(quick.fill("run {changed:tests/*.py}", ["src/x.py"]))
        self.assertIsNone(quick.fill("run {changed}", []))

    def test_one_placeholder_without_a_match_gives_none_for_the_whole_command(self):
        self.files("a.py")
        self.assertIsNone(quick.fill("run {changed:*.py} {changed:*.js}", ["a.py"]))

    def test_a_missing_file_does_not_count(self):
        self.files("a.py")
        self.assertEqual(quick.fill("run {changed}", ["a.py", "gone.py"]), "run a.py")
        self.assertIsNone(quick.fill("run {changed}", ["gone.py"]))

    def test_a_name_with_a_space_is_quoted(self):
        self.files("my test.py")
        got = quick.fill("run {changed}", ["my test.py"])
        quoted = subprocess.list2cmdline(["my test.py"]) if os.name == "nt" else shlex.quote("my test.py")
        self.assertEqual(got, "run " + quoted)

    def test_nothing_known_with_a_placeholder_gives_none(self):
        self.assertIsNone(quick.fill("run {changed}", None))

    def test_root_is_where_the_paths_must_exist(self):
        other = tempfile.TemporaryDirectory()
        self.addCleanup(other.cleanup)
        (Path(other.name) / "z.py").write_text("x\n", encoding="utf-8")
        self.assertEqual(quick.fill("run {changed}", ["z.py"], root=other.name), "run z.py")
        self.assertIsNone(quick.fill("run {changed}", ["z.py"]))

    def test_has_and_unmatched_name_the_placeholder(self):
        self.assertTrue(quick.has("run {changed:a*}"))
        self.assertFalse(quick.has("run it"))
        self.assertEqual(quick.unmatched("run {changed:a*}", ["b.py"]), "{changed:a*}")


if __name__ == "__main__":
    unittest.main()
