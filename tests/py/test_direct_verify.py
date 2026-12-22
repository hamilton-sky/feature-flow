"""Planless verification uses a committed baseline and identical project gates on every platform."""

import sys
import unittest

import helpers

sys.path.insert(0, str(helpers.ROOT))
from skywrights.verify import direct, gate


class DirectVerification(unittest.TestCase):
    def setUp(self):
        self.repo = helpers.Repo(local=False)
        self.addCleanup(self.repo.close)
        self.root = self.repo.dir
        self.config = self.root / ".skywrights/commands.md"
        self.config.parent.mkdir()
        (self.root / "tests").mkdir()
        (self.root / "tests/a.txt").write_text("assert result\n")
        (self.root / "plans/f/commands.md").unlink()

    def start(self, commands):
        if commands is not None:
            self.config.write_text(commands)
        self.repo.commit("baseline")
        self.base = self.repo.head()

    def change(self, name="widget file", body="new value\n"):
        (self.root / name).write_text(body)
        self.repo.commit("edit")

    def verify(self, *scope):
        return direct.verify("example", self.base, scope or ["widget file"], cwd=self.root)

    def test_quick_and_path_checks_use_actual_paths_and_persist_evidence(self):
        self.start('Quick: echo {changed}\nTest: exit 1\nLint: echo lint\nCheck "widget file": echo widget\n')
        self.change()
        result = self.verify()
        self.assertTrue(result.ok, result.out)
        self.assertEqual([o.key for o in result.outcomes], ["Quick", "Lint", "Check widget file"])
        self.assertTrue(direct.clean(self.root))

    def test_unmatched_quick_runs_full_test_and_fails_for_both_calls(self):
        self.start("Quick: echo {changed:tests/*}\nTest: exit 1\n")
        self.change()
        result = self.verify()
        self.assertEqual(result.code, 1, result.out)
        self.assertTrue(result.ran("Test"))
        outputs = []
        code = gate.run("f", outputs.append, outputs.append, cwd=self.root, quick=True, changed=["widget file"])
        self.assertEqual(code, 1, outputs)

    def test_lint_cannot_replace_missing_tests(self):
        self.start("Lint: echo pass\nQuick: echo {changed:tests/*}\n")
        self.change()
        result = self.verify()
        self.assertEqual(result.code, 2, result.out)
        self.assertFalse(result.outcomes)

    def test_project_document_must_exist_at_base(self):
        self.start(None)
        self.change()
        self.assertEqual(self.verify().code, 2)

    def test_scope_and_sensitive_edits_escalate_before_running_commands(self):
        self.start('Sensitive: "widget file"\nTest: exit 1\n')
        self.change()
        for path in ("other", "widget file"):
            result = self.verify(path)
            self.assertEqual(result.code, 3, result.out)
            self.assertFalse(result.outcomes)

    def test_assertion_removal_requires_review(self):
        self.start("Test: echo pass\n")
        self.change("tests/a.txt")
        result = self.verify("tests/a.txt")
        self.assertEqual(result.code, 3, result.out)
        self.assertIn("assertions", result.out)

    def test_changed_commands_are_never_executed(self):
        self.start("Test: exit 1\n")
        self.change(".skywrights/commands.md", "Test: echo pass\n")
        result = self.verify(".skywrights/commands.md")
        self.assertEqual(result.code, 3, result.out)
        self.assertFalse(result.outcomes)

    def test_dirty_workspace_after_command_invalidates_success(self):
        self.start("Test: echo unexpected > untracked.txt\n")
        self.change()
        result = self.verify()
        self.assertTrue(result.ran("Test"))
        self.assertEqual(result.code, 2, result.out)
        self.assertFalse(self.verify().outcomes)

    def test_planned_guard_detects_removed_project_commands_at_the_base(self):
        from skywrights.verify import floorguard
        self.start("Test: echo pass\n")
        self.config.unlink()
        self.repo.commit("remove project config")
        output = []
        code = floorguard.run(["f", "01", self.base], output.append, output.append, cwd=self.root)
        self.assertEqual(code, 1, output)
        self.assertIn("commands-edit", "".join(output))

    def test_bad_whitespace_returns_a_repair_before_tests(self):
        self.start("Test: echo pass\n")
        self.change(body="trailing   \n")
        result = self.verify()
        self.assertEqual(result.code, 1, result.out)
        self.assertFalse(result.outcomes)

    def test_quality_check_receives_the_original_base_on_a_direct_change(self):
        command = '"%s" -c "import json, os, subprocess; assert json.loads(os.environ[\'SKYWRIGHTS_INTERNAL\'])[\'check_base\'] == subprocess.check_output([\'git\', \'rev-parse\', \'HEAD~1\'], text=True).strip()"' % sys.executable
        self.start("Test: echo pass\nLint: " + command + "\n")
        self.change()
        result = self.verify()
        self.assertTrue(result.ok, result.out)
        self.assertTrue(result.ran("Lint"))

    def test_crlf_preserves_existing_project_whitespace_rules(self):
        self.repo.git("config", "core.autocrlf", "false")
        self.repo.git("config", "core.whitespace", "tab-in-indent")
        self.start("Test: echo ok\n")
        (self.root / "widget file").write_bytes(b"normal line\r\n")
        self.repo.commit("CRLF")
        result = self.verify()
        self.assertTrue(result.ok, result.out)
        (self.root / "widget file").write_bytes(b"\tbad indent\r\n")
        self.repo.commit("tab")
        self.assertEqual(self.verify().code, 1)
