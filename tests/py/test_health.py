"""Code health: pyrepnix's audit at a run's start and end, the check of the changed files, and what a lost check does
(conductor/health.py), with a fake `pyrepnix` on PATH."""

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import helpers

sys.path.insert(0, str(helpers.ROOT))
from skywrights.infra import envvars
from skywrights.commands import config, eval_health  # the package under test, from this checkout
from skywrights.conductor import health
from skywrights.conductor.errors import Stop
from skywrights.infra import state
from skywrights.plan import status

FAKE = """import json, sys
from pathlib import Path
here = Path(%r)
with open(str(here / "calls.txt"), "a") as calls:
    calls.write(" ".join(sys.argv[1:]) + "\\n")
if sys.argv[1] == "audit":
    sys.stdout.write((here / "audit.json").read_text())
else:
    sys.stdout.write(json.dumps({"results": json.loads((here / "check.json").read_text()).get(sys.argv[2], [])}))
"""


def audit(**coverage):
    return {"categories": [{"category": k.replace("_", "-"), "coverage": v} for k, v in coverage.items()]}


class Settings:
    def __init__(self, mode):
        self.mode = mode


class Run:
    """The few parts of the conductor health.py uses."""

    def __init__(self, top, mode="feature"):
        self.top, self.feature, self.settings, self.logged = top, "f", Settings(mode), []
        self.commands = top / "plans" / "f" / "commands.md"
        self.state_file = state.state_path(state.state_dir(top), "f")

    def show_head(self, path):
        return path.read_text(encoding="utf-8") if path.is_file() else ""

    def log(self, event):
        self.logged.append(event)


class HealthTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name).resolve()
        self.top, self.fake = root / "repo", root / "bin"
        self.fake.mkdir()
        (self.top / "plans" / "f").mkdir(parents=True)
        (self.top / "plans" / "f" / "commands.md").write_text("Test: `true`\n", encoding="utf-8")
        (self.top / "app.py").write_text("x = 1\n", encoding="utf-8")
        for args in (("init", "-q"), ("config", "user.email", "t@t"), ("config", "user.name", "t"),
                     ("add", "-A"), ("commit", "-qm", "init")):
            self.git(*args)
        script = self.fake / "fake.py"
        script.write_text(FAKE % str(self.fake), encoding="utf-8")
        if sys.platform == "win32":
            (self.fake / "pyrepnix.cmd").write_text('@"%s" "%s" %%*\r\n' % (sys.executable, script), encoding="utf-8")
        else:
            exe = self.fake / "pyrepnix"
            exe.write_text('#!/bin/sh\nexec "%s" "%s" "$@"\n' % (sys.executable, script), encoding="utf-8")
            exe.chmod(0o755)
        saved = {k: os.environ.get(k) for k in ("PATH", envvars.CHANNEL)}
        os.environ.update({"PATH": str(self.fake) + os.pathsep + (saved["PATH"] or "")})
        envvars.put("health", "auto")
        self.addCleanup(self.restore, saved)
        self.answer(audit(tests="covered", lint="covered", types="missing"), {})

    @staticmethod
    def restore(saved):
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def git(self, *args):
        subprocess.run(["git"] + list(args), cwd=str(self.top), check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    def answer(self, audited, checked):
        (self.fake / "audit.json").write_text(json.dumps(audited), encoding="utf-8")
        (self.fake / "check.json").write_text(json.dumps(checked), encoding="utf-8")

    def calls(self):
        path = self.fake / "calls.txt"
        return path.read_text(encoding="utf-8").splitlines() if path.exists() else []

    def change(self):
        (self.top / "app.py").write_text("import os\nx = 1\n", encoding="utf-8")
        self.git("commit", "-qam", "build")

    def report(self):
        return health.read(self.top / state.STATE_DIR, "f")

    def test_the_first_start_keeps_the_audit_and_a_resume_keeps_it(self):
        run = Run(self.top)
        health.start(run)
        self.answer(audit(tests="missing"), {})
        health.start(run)
        kept = json.loads(state.read_text(health._path(run, "health-start")))
        self.assertEqual(kept["categories"], {"tests": "covered", "lint": "covered", "types": "missing"})
        self.assertEqual(self.calls(), ["audit --format json"])
        self.assertEqual(run.logged, ["HEALTH-START 2 covered"])

    def test_the_end_checks_changed_files_and_writes_the_report(self):
        run = Run(self.top)
        health.start(run)
        self.change()
        lint_findings = [{"provider": "ruff", "status": "fail", "findings": [
            {"file": "app.py", "category": "lint"}, {"file": "other.py", "category": "lint"}]}]
        self.answer(audit(tests="covered", lint="covered", types="covered"), {"lint": lint_findings})
        health.end(run)
        got = self.report()
        self.assertEqual((got["gained"], got["lost"], got["new"], got["elsewhere"]), (["types"], [], {"lint": 1}, 1))
        self.assertEqual(got["checked"], ["lint", "types"])  # tests ran in the gate already
        self.assertTrue(any(c.startswith("check lint --changed ") for c in self.calls()))
        self.assertFalse(any(c.startswith("check tests") for c in self.calls()))
        self.assertEqual(run.logged[-1], "HEALTH-END 2 -> 3 covered (+types); 1 new finding(s) in changed files (lint 1)")
        self.assertFalse(health._path(run, "health-start").exists())

    def test_finding_on_a_changed_path_with_spaces_and_unicode_is_in_scope(self):
        run = Run(self.top)
        health.start(run)
        path = "two words/\u03c0.py"
        (self.top / path).parent.mkdir()
        (self.top / path).write_text("import os\n", encoding="utf-8")
        self.git("add", path)
        self.git("commit", "-qm", "add file with spaces")
        self.answer(audit(tests="covered", lint="covered"), {"lint": [
            {"status": "fail", "findings": [{"file": path}, {"file": "words/\u03c0.py"}]}]})
        health.end(run)
        report = self.report()
        self.assertEqual((report["new"], report["elsewhere"]), ({"lint": 1}, 1))
        self.assertEqual(report["head"], subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=self.top, text=True).strip())

    def test_raw_git_names_preserve_control_characters_and_whitespace(self):
        names = [" π.txt", "x\ty", "x\r\ny", "x\u2028y", "last "]
        result = subprocess.CompletedProcess([], 0, ("\0".join(names) + "\0").encode())
        with mock.patch.object(subprocess, "run", return_value=result):
            self.assertEqual(health.git.changed_paths("base", "head"), names)

    def test_a_lost_check_stops_a_careful_run_unless_config_is_allowed(self):
        run = Run(self.top, mode="careful")
        health.start(run)
        self.change()
        self.answer(audit(tests="covered", lint="missing", types="missing"), {})
        with self.assertRaises(Stop) as stop:
            health.end(run)
        self.assertIn("no longer has lint", str(stop.exception))
        self.assertTrue(health._path(run, "health-start").exists())  # the next try compares with the same start
        run.commands.write_text("Test: `true`\nFloor: allow config, reason: moving to ruff\n", encoding="utf-8")
        health.end(run)
        self.assertEqual(self.report()["lost"], ["lint"])

    def test_a_lost_check_is_a_warning_in_other_modes(self):
        run = Run(self.top, mode="small")
        health.start(run)
        self.change()
        self.answer(audit(tests="covered", lint="partial", types="missing"), {})
        health.end(run)
        self.assertIn("HEALTH-LOST warning only, mode small", run.logged)
        self.assertEqual(self.report()["lost"], ["lint"])

    def test_off_missing_or_broken_never_stops(self):
        run = Run(self.top)
        envvars.put("health", "off")
        health.start(run)
        self.assertEqual(self.calls(), [])
        envvars.put("health", "auto")
        run.commands.write_text("Health: off\n", encoding="utf-8")
        health.start(run)
        self.assertEqual(self.calls(), [])
        run.commands.write_text("Test: `true`\n", encoding="utf-8")
        (self.fake / "audit.json").write_text("not json", encoding="utf-8")
        health.start(run)
        self.assertEqual(run.logged, ["HEALTH-SKIP audit failed"])
        health.end(run)  # no start: nothing to compare
        self.assertIsNone(self.report())

    def test_a_check_that_gives_no_report_is_named(self):
        got = health.check(str(self.fake / ("pyrepnix.cmd" if sys.platform == "win32" else "pyrepnix")), self.top,
                           "HEAD", ["lint", "nope"], {"app.py"}, seconds=0)
        self.assertEqual(got["skipped"], ["lint", "nope"])

    def test_eval_and_config_show_it(self):
        run = Run(self.top)
        health.start(run)
        self.change()
        health.end(run)
        record = eval_health.summary(self.top, "f")
        self.assertEqual(eval_health.lines(record), ["  code health: 2 -> 2 covered; 0 new finding(s) in changed files"])
        self.assertEqual(eval_health.lines({}), [])

    def test_config_shows_the_row(self):
        commands = self.top / "plans" / "f" / "commands.md"
        commands.write_text("Health: off\n", encoding="utf-8")
        self.assertEqual(self.health_row(commands), ("off", "commands.md (Health: off)"))
        commands.write_text("Test: `true`\n", encoding="utf-8")
        self.assertEqual(self.health_row(commands), ("on, pyrepnix found", "built-in"))

    def health_row(self, commands):
        from skywrights.conductor.settings import Settings

        cwd = os.getcwd()
        os.chdir(str(self.top))
        try:
            rows = config.rows({}, Settings.load("f", {}), commands)
        finally:
            os.chdir(cwd)
        return [(value, source) for name, value, source in rows if name == "code health"][0]


class LintTests(unittest.TestCase):
    def test_a_health_value_other_than_on_or_off_fails_lint(self):
        repo = helpers.Repo(tickets=())
        self.addCleanup(repo.close)
        cwd = os.getcwd()
        os.chdir(str(repo.dir))
        self.addCleanup(os.chdir, cwd)
        Path("plans/f/tasks/01-a.md").write_text(
            "# T\n\nType: task\nStatus: open\nBlocked by: —\nTest first: no\nLevel: 2\n\nbody\n\n## Done when\n\n- x\n"
            "\n```check\n$ true\n```\n", encoding="utf-8")
        for value, code in (("off", 0), ("maybe", 1)):
            Path("plans/f/commands.md").write_text("# Commands: f\n\nTest: `python3 -c pass`\nHealth: %s\n" % value,
                                                   encoding="utf-8")
            out = io.StringIO()
            self.assertEqual(status.run(["f", "--lint"], out, io.StringIO()), code, out.getvalue())
        self.assertIn("commands.md Health: must be on or off", out.getvalue())


class LineTests(unittest.TestCase):
    def test_line_names_what_was_not_checked(self):
        report = {"before": {"lint": "covered"}, "after": {"lint": "covered"}, "new": {}, "errors": ["types: timed out"],
                  "skipped": ["security"]}
        self.assertEqual(health.line(report), "1 -> 1 covered; 0 new finding(s) in changed files; not checked: "
                                              "types: timed out, security")


if __name__ == "__main__":
    unittest.main()
