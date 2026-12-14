"""Story 4: a Quick command names the files a ticket changed."""

import importlib
import os
import re
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from story_support import PYTHON, ROOT, SMOKE, CHECK, Repo, ticket_text

sys.path.insert(0, str(ROOT))


def ran(text):
    return sum(int(n) for n in re.findall(r"(?m)^Ran (\d+) tests?", text))


class Story4Fill(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cwd = os.getcwd()
        os.chdir(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(os.chdir, self.cwd)

    def files(self, *names):
        for name in names:
            path = Path(name)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("x\n", encoding="utf-8")

    def fill(self, command, changed):
        try:
            module = importlib.import_module("feature_flow.verify.quick")
        except ImportError as err:
            self.fail("feature_flow.verify.quick is missing: %s" % err)
        return module.fill(command, changed)

    # A `Quick:` value may hold `{changed}` (every file the ticket changed outside its plan folder) ... The
    # conductor replaces it with the file names, quoted for the shell.
    def test_changed_is_replaced_with_every_changed_file_quoted_for_the_shell(self):
        self.files("a.py", "b/c d.py")
        filled = self.fill("runner {changed}", ["a.py", "b/c d.py"])
        self.assertIsNotNone(filled)
        self.assertEqual(shlex.split(filled), ["runner", "a.py", "b/c d.py"])

    # ... or `{changed:GLOB}` (those matching GLOB).
    def test_changed_with_a_glob_keeps_only_the_matching_files(self):
        self.files("tests/py/test_a.py", "tests/py/test_b.py", "src/x.py", "tests/viewer.test.js")
        filled = self.fill("runner {changed:tests/py/test_*.py}",
                           ["tests/py/test_a.py", "src/x.py", "tests/viewer.test.js", "tests/py/test_b.py"])
        self.assertIsNotNone(filled)
        self.assertEqual(shlex.split(filled), ["runner", "tests/py/test_a.py", "tests/py/test_b.py"])

    # GLOB follows `tickets.matches_sensitive`: `*` crosses folders.
    def test_a_star_in_the_glob_crosses_folders(self):
        self.files("a/b/c/test_deep.py", "top.txt")
        filled = self.fill("runner {changed:*.py}", ["a/b/c/test_deep.py", "top.txt"])
        self.assertIsNotNone(filled)
        self.assertEqual(shlex.split(filled), ["runner", "a/b/c/test_deep.py"])

    # When no changed file matches, Quick is skipped ... (`fill` returns `None` when one matches no existing file)
    def test_no_matching_file_gives_none(self):
        self.files("src/x.py")
        self.assertIsNone(self.fill("runner {changed:tests/py/test_*.py}", ["src/x.py"]))
        self.assertIsNone(self.fill("runner {changed}", []))


class Story4Shard(unittest.TestCase):
    def shard(self, *files):
        result = subprocess.run([sys.executable, "tests/shard.py", "only"] + list(files), cwd=str(ROOT),
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
        return result.returncode, result.stdout

    def plain(self, name):
        result = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests/py", "-p", name],
                                cwd=str(ROOT), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
        return ran(result.stdout)

    # `python3 tests/shard.py only <test files>` runs just those files of `tests/py`.
    def test_shard_only_runs_just_the_named_files(self):
        expected = self.plain("test_clean.py")
        self.assertGreater(expected, 0)
        code, out = self.shard("tests/py/test_clean.py")
        self.assertEqual(code, 0, out)
        self.assertEqual(ran(out), expected, out)

    def test_shard_only_runs_every_named_file_and_nothing_else(self):
        expected = self.plain("test_clean.py") + self.plain("test_gate.py")
        code, out = self.shard("tests/py/test_clean.py", "tests/py/test_gate.py")
        self.assertEqual(code, 0, out)
        self.assertEqual(ran(out), expected, out)


class Story4Conductor(unittest.TestCase):
    """A Quick with a placeholder, through the conductor: the gate after a ticket and test first."""

    def setUp(self):
        self.out = tempfile.TemporaryDirectory()  # markers written outside the repo
        self.addCleanup(self.out.cleanup)
        self.marker = Path(self.out.name)
        script = self.marker / "quick.py"
        # records its arguments; red until code.txt exists (like a test that fails before the code)
        script.write_text("import os, sys\nopen(%r, 'a').write(repr(sys.argv[1:]) + '\\n')\n"
                          "sys.exit(0 if os.path.exists('code.txt') or os.path.exists(%r) else 1)\n"
                          % (str(self.marker / "quick.log"), str(self.marker / "always-green")),
                          encoding="utf-8")
        self.script = script

    def repo(self, quick, test_first="no", extra=""):
        repo = Repo(tickets=())
        self.addCleanup(repo.close)
        test = ("%s -c \"import sys; open(%r, 'a').write('test\\n'); sys.exit(1)\""
                % (PYTHON, str(self.marker / "test.log")))
        build = "%s -c \"open(%r, 'a').write('build\\n')\"" % (PYTHON, str(self.marker / "build.log"))
        lint = "%s -c \"open(%r, 'a').write('lint\\n')\"" % (PYTHON, str(self.marker / "lint.log"))
        repo.path("plans/f/commands.md").write_text(
            "# Commands: f\n\nSmoke: `%s`\nBuild: `%s`\nLint: `%s`\nTest: `%s`\nQuick: `%s %s %s`\n%s"
            % (SMOKE, build, lint, test, PYTHON, self.script, quick, extra), encoding="utf-8")
        text = ticket_text(1, ["Level: 2"], "—").replace("Test first: no", "Test first: %s" % test_first)
        repo.path("plans/f/tasks/01-a.md").write_text(text, encoding="utf-8")
        repo.path("plans/f/tasks/02-b.md").write_text(ticket_text(2, ["Level: 2"], "01"), encoding="utf-8")
        repo.commit("plan")
        env = {"FLOW_TICKETS_PER_SESSION": "99", "FLOW_SCOUTS": "off", "FLOW_CODEINTEL": "off"}
        rc, out = repo.flow("start", **env)
        self.assertEqual(rc, 0, out)
        env["FLOW_SESSION"] = out.split()[1]
        self.assertTrue(repo.flow("next", **env)[1].startswith("BUILD"))
        return repo, env

    def read(self, name):
        path = self.marker / name
        return path.read_text(encoding="utf-8").splitlines() if path.exists() else []

    def finish(self, repo, files, message="work"):
        for rel in files:
            repo.path(rel).parent.mkdir(parents=True, exist_ok=True)
            repo.path(rel).write_text("x\n", encoding="utf-8")
        repo.set_status("plans/f/tasks/01-a.md", "resolved")
        repo.commit(message)

    # When no changed file matches, Quick is skipped and the gate output says so; the gate's Build and Lint still
    # run, and Test does not take Quick's place.
    def test_no_matching_file_skips_quick_but_build_and_lint_still_run_and_test_does_not_replace_it(self):
        repo, env = self.repo("{changed:tests/*.nomatch}")
        self.finish(repo, ["code.txt"])
        rc, out = repo.flow("next", **env)
        self.assertEqual(self.read("quick.log"), [])  # Quick itself never ran
        self.assertGreaterEqual(len(self.read("build.log")), 1)
        self.assertGreaterEqual(len(self.read("lint.log")), 1)
        self.assertEqual(self.read("test.log"), [])
        self.assertTrue(out.startswith("REVIEW") or out.startswith("BUILD %s" % "plans/f/tasks/02-b.md"), out)
        self.assertNotIn("round 1", repo.path("plans/f/tasks/01-a.md").read_text(encoding="utf-8"))

    # Quick with a placeholder gets the ticket's changed files: only the ones matching.
    def test_the_quick_command_after_a_ticket_gets_the_changed_matching_files(self):
        repo, env = self.repo("{changed:tests/*.txt}")
        self.finish(repo, ["code.txt", "tests/t.txt", "tests/other.md"])
        repo.flow("next", **env)
        self.assertEqual(self.read("quick.log"), ["['tests/t.txt']"])

    # Test first, with such a Quick, runs only the ticket's new test files at the failing-test commit, never the
    # whole Test command ...
    def test_test_first_runs_only_the_new_test_files_through_quick_never_the_test_command(self):
        repo, env = self.repo("{changed:tests/*.txt}", test_first="yes")
        self.finish(repo, ["tests/t.txt"], "test: failing test")
        self.finish(repo, ["code.txt"], "feat: code")
        rc, out = repo.flow("next", **env)
        self.assertIn("TESTFIRST-PASS", repo.log(), out)
        self.assertIn("['tests/t.txt']", self.read("quick.log"))
        self.assertEqual(self.read("test.log"), [])

    # ... a Quick that passes there fails the check.
    def test_a_quick_that_passes_at_the_failing_test_commit_fails_test_first(self):
        repo, env = self.repo("{changed:tests/*.txt}", test_first="yes")
        (self.marker / "always-green").write_text("x", encoding="utf-8")  # Quick passes whatever the commit
        self.finish(repo, ["tests/t.txt"], "test: a test that passes")
        self.finish(repo, ["code.txt"], "feat: code")
        rc, out = repo.flow("next", **env)
        self.assertIn("['tests/t.txt']", self.read("quick.log"))
        self.assertIn("TESTFIRST-FAIL", repo.log())
        self.assertEqual(self.read("test.log"), [])

    # When no changed file matches, test first runs the Test command as before.
    def test_test_first_falls_back_to_the_test_command_when_no_file_matches(self):
        repo, env = self.repo("{changed:tests/*.nomatch}", test_first="yes")
        self.finish(repo, ["tests/t.txt"], "test: failing test")
        self.finish(repo, ["code.txt"], "feat: code")
        repo.flow("next", **env)
        self.assertEqual(self.read("quick.log"), [])
        self.assertGreaterEqual(len(self.read("test.log")), 1)


if __name__ == "__main__":
    unittest.main()
