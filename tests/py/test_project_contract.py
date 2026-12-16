"""The CLI, verification and plan previews agree on project-defined checks and ticket folders."""

import io
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import helpers

sys.path.insert(0, str(helpers.ROOT))
from feature_flow.commands import config, drive_result
from feature_flow.conductor import modefit
from feature_flow.pages import flow_page, flow_plan
from feature_flow.plan import commands, lint, status, tickets
from feature_flow.verify import gate


class ProjectContract(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.top = Path(temp.name)
        self.plan = self.top / ".scratch" / "demo"
        self.folder = self.plan / "issues"
        self.folder.mkdir(parents=True)
        self.file = self.plan / "commands.md"
        self.file.write_text("Test: verify\n", encoding="utf-8")
        (self.folder / "01-one.md").write_text("# Example\nStatus: open\nCheck: none manual\n", encoding="utf-8")
        self.env = {"FLOW_DIR": ".scratch", "FLOW_TICKETS": "issues"}

    def test_custom_ticket_layout_on_all_surfaces(self):
        with patch.dict(os.environ, self.env):
            self.assertEqual(modefit.facts(self.plan).count, 1)
            out = io.StringIO()
            self.assertEqual(status.run(["demo", "--next"], out, io.StringIO(), cwd=self.top), 0)
            self.assertIn(".scratch/demo/issues/01-one.md", out.getvalue())
        self.assertEqual(flow_page.folders(self.top, "demo", self.env), (None, self.plan))
        self.assertEqual(flow_plan.Plan(self.plan, self.env).graph.order, [1])
        self.assertEqual(flow_plan.build_section(self.plan, self.top, "demo", self.env)[1], "0 of 1 tickets done")
        self.assertEqual([item["num"] for item in drive_result.ticket_list(self.top, "demo", self.env)], ["01"])

    def test_duplicate_single_commands_fail_lint_and_gate(self):
        self.file.write_text("Test: verify\nTest: another\n", encoding="utf-8")
        with patch.dict(os.environ, self.env):
            errors, _ = lint.plan_problems(self.plan, cwd=self.top)
            out, err = [], []
            self.assertEqual(gate.run("demo", out.append, err.append, cwd=self.top), 2)
        self.assertIn("commands.md line 2: duplicate Test command", errors)
        self.assertIn("duplicate Test", "".join(err))
        self.assertEqual(out, [])

    def test_malformed_path_stops_before_any_check_can_be_skipped(self):
        for path in ('"apps/My App/', "'folder/", '""', '"  "'):
            with self.subTest(path=path), patch.dict(os.environ, self.env):
                self.file.write_text("Test: verify\nCheck %s: verify-app\n" % path, encoding="utf-8")
                errors, _ = lint.plan_problems(self.plan, cwd=self.top)
                out, err = [], []
                self.assertEqual(gate.run("demo", out.append, err.append, cwd=self.top), 2)
                self.assertIn("commands.md line 2", "".join(err))
                self.assertIn(err[0].removeprefix("gate: ").strip(), errors)
                self.assertEqual(out, [])

    def test_repeated_checks_and_shell_text_survive_preview(self):
        self.file.write_text('Test: `verify "a`b`c"`\nCheck apps/A B/: one\nCheck "apps/A B/": two\n'
                             'Check unused/: `<placeholder>`\n', encoding="utf-8")
        self.assertEqual(tickets.commands_value(self.file, "Test"), 'verify "a`b`c"')
        self.assertEqual(gate.path_checks(self.file), [("apps/A B/", "one"), ("apps/A B/", "two")])
        self.assertFalse(commands.read(self.file).errors)
        preview = flow_plan.checks_text(flow_plan.Plan(self.plan, self.env))
        with patch.dict(os.environ, dict(self.env, FLOW_DIR=str(self.plan.parent))):
            out = io.StringIO()
            self.assertEqual(config.main(["demo"], out, io.StringIO()), 0)
        for text in (preview, out.getvalue()):
            self.assertIn("Check apps/A B/", text)
            self.assertNotIn("unused/", text)

    def test_quoted_and_legacy_path_lists(self):
        for key, reader in (("Rules", tickets.rules_paths), ("Sensitive", tickets.sensitive_patterns)):
            text = key + ': "shared docs/a, b.md", old/path other/path'
            self.assertEqual(reader(text), ["shared docs/a, b.md", "old/path", "other/path"])
