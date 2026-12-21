"""`retro` holds the views that used to be four commands: --report, --eval, --usage and --models. The old verbs,
`status` and `import` are gone."""

import json
import subprocess
import sys
import tempfile
import unittest

import helpers
from helpers import ROOT, Repo
from test_report import LOG


class RetroViews(unittest.TestCase):
    def setUp(self):
        self.repo = Repo(tickets=(("01-a", "A", "—"),))
        self.addCleanup(self.repo.close)
        folder = self.repo.dir / ".skywrights" / "state"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "flow-f.log").write_text(LOG, encoding="utf-8")
        self.home = tempfile.TemporaryDirectory()
        self.addCleanup(self.home.cleanup)

    def skywrights(self, *args):
        env = helpers.pack(dict(helpers.clean_environ(), PYTHONPATH=str(ROOT)))
        done = subprocess.run([sys.executable, "-B", "-m", "skywrights", *args], cwd=self.repo.dir, env=env,
                              stdin=subprocess.DEVNULL, capture_output=True, text=True)
        return done.returncode, done.stdout, done.stderr

    def test_report_prints_the_log_summary(self):
        code, out, err = self.skywrights("retro", "f", "--report")
        self.assertEqual(code, 0, err)
        self.assertIn("report for f: 15 log line(s)", out)

    def test_usage_records_and_then_shows_the_tokens(self):
        code, out, err = self.skywrights("retro", "f", "--usage")
        self.assertEqual((code, "no recorded usage for f yet" in out), (0, True), err)
        code, out, err = self.skywrights("retro", "f", "--usage", "builder", "900", "sonnet")
        self.assertEqual((code, out.strip()), (0, "OK f builder 900"), err)
        code, out, err = self.skywrights("retro", "f", "--usage")
        self.assertEqual(code, 0, err)
        self.assertIn("builder", out)
        self.assertIn("900", out)

    def test_models_previews_the_assignments(self):
        code, out, err = self.skywrights("retro", "--models", "--launcher", "subagent", "--role", "planner")
        self.assertEqual(code, 0, err)
        self.assertIn("planner", json.loads(out)["agents"])

    def test_eval_records_the_run(self):
        code, out, err = self.skywrights("retro", "f", "--eval", "--claude-home", self.home.name)
        self.assertEqual(code, 0, err)
        record = json.loads((self.repo.dir / "plans" / "f" / "eval.json").read_text(encoding="utf-8"))
        self.assertEqual(record["feature"], "f")

    def test_the_views_stand_alone_and_their_options_need_their_view(self):
        for args in (("f", "--report", "--eval"), ("f", "--report", "--strict"), ("f", "--usage", "--format", "json"),
                     ("f", "--later"), ("f", "--launcher", "codex"), ("f", "builder", "9"), ("--report",),
                     ("--eval",), ("--usage",), ("f", "--report", "builder")):
            with self.subTest(args=args):
                code, out, err = self.skywrights("retro", *args)
                self.assertEqual(code, 2, (out, err))

    def test_the_standalone_verbs_are_gone(self):
        for args in (("report", "f"), ("eval", "f"), ("models",), ("usage", "f"), ("status", "f"),
                     ("import", "tasks.md", "f")):
            with self.subTest(command=args[0]):
                code, out, err = self.skywrights(*args)
                self.assertEqual(code, 2, (out, err))
                self.assertIn("unknown command: %s" % args[0], err)


if __name__ == "__main__":
    unittest.main()
