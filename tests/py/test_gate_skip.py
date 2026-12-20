"""A full gate run that already passed at this exact tree is not run again. Each case counts real runs of a Test
command that appends a line to a file outside the tree, against a real Repo."""

import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import helpers

sys.path.insert(0, str(helpers.ROOT))
from feature_flow.conductor import buildchecks, gatenote, gateskip
from feature_flow.conductor.errors import Stop
from feature_flow.infra import proc


class Handle:
    """The parts of the conductor the gate reads, over a throwaway repo."""

    def __init__(self, base=""):
        self.scripts = Path("scripts")
        self.feature = "f"
        self.plan = Path("plans") / "f"
        self.commands = self.plan / "commands.md"
        self.gate_timeout = 1
        self.gate_on = True
        self.quick = False
        self.st = {"base": base}
        self.events = []

    def get(self, key, default=""):
        return self.st.get(key, default)

    def log(self, event):
        self.events.append(event)

    def at(self, path):
        return Path(path)

    def gate_quick(self):
        return self.quick


class GateSkip(unittest.TestCase):
    def setUp(self):
        self.repo = helpers.Repo(local=False)
        self.here = os.getcwd()
        os.chdir(str(self.repo.dir))
        env = {k: v for k, v in os.environ.items() if not k.startswith("FLOW_")}
        self.env = mock.patch.dict(os.environ, env, clear=True)
        self.env.start()
        self.counter = Path(tempfile.mkdtemp()) / "runs.txt"  # outside the tree
        self.addCleanup(shutil.rmtree, str(self.counter.parent), True)
        self.commands("pass")
        self.repo.commit("commands")
        self.c = Handle()

    def tearDown(self):
        self.env.stop()
        os.chdir(self.here)
        self.repo.close()

    def commands(self, code, quick=None):
        count = "open(%r, 'a').write('x\\n'); " % str(self.counter)
        lines = ["# Commands: f", "", 'Test: `"%s" -c "%s%s"`' % (sys.executable, count, code)]
        if quick:
            lines.append('Quick: `"%s" -c "%s%s"`' % (sys.executable, count, quick))
        self.repo.path("plans/f/commands.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    def runs(self):
        return len(self.counter.read_text(encoding="utf-8").split()) if self.counter.exists() else 0

    def full(self, c=None):
        return buildchecks.Gate(quick=False).run(c or self.c)

    def test_windows_shell_contents_are_a_reuse_input(self):
        shell = self.counter.parent / "cmd.exe"
        shell.write_bytes(b"original shell")
        checks = ('"%s" -c "pass"' % sys.executable,)
        with mock.patch.object(gateskip.sys, "platform", "win32"), mock.patch.dict(
            os.environ, {"ComSpec": str(shell)}
        ):
            with mock.patch.object(proc.subprocess, "Popen") as popen:
                popen.return_value.wait.return_value = 0
                self.assertEqual(proc.run(checks[0], True, None, None), (0, False))
                self.assertEqual(popen.call_args.kwargs["executable"], str(shell))
            before = gateskip._external(self.repo.dir, checks)
            self.assertIsNotNone(before)
            shell.write_bytes(b"replacement shell")
            after = gateskip._external(self.repo.dir, checks)
            self.assertIsNotNone(after)
            self.assertNotEqual(after, before)
            shell.unlink()
            self.assertIsNone(gateskip._external(self.repo.dir, checks))

    def test_a_second_full_run_at_the_same_commit_is_skipped_and_logged(self):
        self.assertEqual(self.full(), (None, "", []))
        self.assertEqual(self.runs(), 1)
        self.c.events = []
        self.assertEqual(self.full(), (None, "", []))
        self.assertEqual(self.runs(), 1)
        self.assertEqual(self.c.events, ["GATE-SKIP-UNCHANGED " + self.repo.head()[:12]])
        self.assertEqual(self.c.st["gate_at"], "full " + self.repo.head())
        self.assertIn("reused", gatenote.gate_note(self.c, self.repo.head()))

    def test_required_execution_cannot_reuse_an_exit_only_pass(self):
        self.assertEqual(self.full(), (None, "", []))
        self.c.all = {"test_evidence": "required"}
        self.assertFalse(gateskip.current(self.c))
        with self.assertRaisesRegex(Stop, "evidence is missing"):
            self.full()
        self.assertEqual(self.runs(), 2)
        self.assertNotIn("reused", gatenote.gate_note(self.c, self.repo.head()))

    def test_proof_is_withheld_for_changed_commands_and_inputs_at_the_same_commit(self):
        self.full()
        head = self.repo.head()
        self.assertIn("MET (conductor)", gatenote.gate_note(self.c, head))
        self.repo.path("config.txt").write_text("changed")
        self.assertNotIn("MET (conductor)", gatenote.gate_note(self.c, head))
        self.repo.path("config.txt").unlink()
        self.commands("print(123)")
        self.assertNotIn("MET (conductor)", gatenote.gate_note(self.c, head))

    def test_the_key_is_the_commit_and_a_digest(self):
        self.full()
        commit, _, digest = self.c.st["gate_green"].partition(" ")
        self.assertEqual(commit, self.repo.head())
        self.assertRegex(digest, r"^[0-9a-f]{64}$")
        self.assertEqual(self.c.st["gate_green"], gateskip.candidate(self.c, None)[0])
        self.assertNotEqual(gateskip.key(self.c, ["a.txt"]), gateskip.key(self.c, []))
        self.assertEqual(gateskip.key(self.c, ["b", "a"]), gateskip.key(self.c, ["a", "b"]))
        self.assertNotEqual(gateskip.key(self.c, None), gateskip.key(self.c, []))
        self.assertNotEqual(gateskip.key(self.c, ["a\nb"]), gateskip.key(self.c, ["a", "b"]))
        self.commands("exit(0)")  # other commands.md text at the same commit
        self.assertNotEqual(self.c.st["gate_green"], gateskip.candidate(self.c, None)[0])

    def test_empty_diff_cannot_skip_required_checks_when_range_is_unknown(self):
        with self.c.commands.open("a", encoding="utf-8") as commands:
            commands.write('Check app/: "%s" -c "raise SystemExit(1)"\n' % sys.executable)
        self.repo.commit("require app check")
        self.c.st["base"] = self.repo.head()
        self.assertIsNone(self.full()[0])
        self.c.st["base"] = ""
        self.assertEqual(self.full()[0], "gate (full)")
        self.assertEqual(self.runs(), 2)

    def test_nested_bytecode_does_not_change_verification_inputs(self):
        self.repo.path(".gitignore").write_text("__pycache__/\nlocal.env\n", encoding="utf-8")
        self.repo.commit("ignore runtime files")
        before = gateskip.fingerprint(self.repo.dir)
        cache = self.repo.path("pkg/sub/__pycache__")
        cache.mkdir(parents=True)
        (cache / "generated.pyc").write_bytes(b"bytecode")
        self.assertEqual(gateskip.fingerprint(self.repo.dir), before)
        self.repo.path("local.env").write_text("MODE=test\n", encoding="utf-8")
        self.assertNotEqual(gateskip.fingerprint(self.repo.dir), before)

    def test_ignored_file_limit_and_literal_name_are_preserved(self):
        self.repo.path(".gitignore").write_text("ignored/\n", encoding="utf-8")
        self.repo.commit("ignore generated files")
        folder = self.repo.path("ignored")
        folder.mkdir()
        for index in range(511):
            (folder / str(index)).touch()
        renamed = folder / ("local config" if os.name == "nt" else "local\rconfig")
        renamed.write_text("one", encoding="utf-8")
        first = gateskip.fingerprint(self.repo.dir)
        self.assertTrue(first)
        renamed.write_text("two", encoding="utf-8")
        second = gateskip.fingerprint(self.repo.dir)
        self.assertNotEqual(second, first)
        extra = folder / "extra"
        extra.touch()
        self.assertIsNone(gateskip.fingerprint(self.repo.dir))
        extra.unlink()
        self.assertEqual(gateskip.fingerprint(self.repo.dir), second)

    @unittest.skipIf(os.name == "nt", "requires POSIX execute permissions")
    def test_ignored_input_permission_change_reruns_at_the_same_revision(self):
        self.repo.path(".gitignore").write_text("local-tool\n", encoding="utf-8")
        self.commands("import os; assert os.access('local-tool', os.X_OK)")
        self.repo.commit("check an ignored local executable")
        head = self.repo.head()
        tool = self.repo.path("local-tool")
        tool.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        tool.chmod(0o755)
        self.assertIsNone(self.full()[0])
        self.assertEqual(self.runs(), 1)

        tool.chmod(0o644)
        self.assertEqual(self.repo.head(), head)
        self.assertEqual(self.repo.porcelain(), "")
        self.assertEqual(self.full()[0], "gate (full)")
        self.assertEqual(self.runs(), 2)

    def test_a_new_commit_runs_again(self):
        self.full()
        self.repo.path("a.txt").write_text("a\n", encoding="utf-8")
        self.repo.commit("work")
        self.full()
        self.assertEqual(self.runs(), 2)

    def test_plan_edit_reruns_at_the_reported_revision(self):
        self.full()
        self.repo.path("plans/f/map.md").write_text("# Map", encoding="utf-8")
        self.repo.commit("update map")
        self.assertIsNone(self.full()[0])
        self.assertEqual(self.runs(), 2)
        self.assertIn(self.repo.head()[:12], gatenote.gate_note(self.c, self.repo.head()))
        self.assertNotIn("reused", gatenote.gate_note(self.c, self.repo.head()))

    def test_fixture_change_delete_rename_and_mixed_edit_invalidate_pass(self):
        path = self.repo.path("plans/f/fixtures/expected.txt")
        path.parent.mkdir()
        self.commands("assert open('plans/f/fixtures/expected.txt').read() == 'yes'")
        for change in ("edit", "delete", "rename", "mixed"):
            with self.subTest(change=change):
                path.write_text("yes", encoding="utf-8")
                self.repo.commit("valid fixture")
                self.assertIsNone(self.full()[0])
                count = self.runs()
                if change == "delete":
                    path.unlink()
                elif change == "rename":
                    path.rename(path.with_name("old.txt"))
                else:
                    path.write_text("no", encoding="utf-8")
                if change == "mixed":
                    self.repo.path("plans/f/map.md").write_text("map", encoding="utf-8")
                self.repo.commit(change)
                self.assertEqual(self.full()[0], "gate (full)")
                self.assertEqual(self.runs(), count + 1)

    def test_reuse_preserves_build_only_evidence(self):
        self.repo.path("plans/f/commands.md").write_text('Build: `"%s" -c "pass"`\n' % sys.executable,
                                                         encoding="utf-8")
        self.repo.commit("no Test")
        for _ in range(2):
            self.assertIsNone(self.full()[0])
            self.assertEqual(self.c.st["gate_at"], "build " + self.repo.head())
            self.assertIn("ran no test suite", gatenote.gate_note(self.c, self.repo.head()))

    def test_a_commit_that_touches_the_acceptance_folder_runs_again(self):
        self.full()
        self.repo.path("plans/f/acceptance").mkdir(parents=True, exist_ok=True)
        self.repo.path("plans/f/acceptance/test_a.py").write_text("x = 1\n", encoding="utf-8")
        self.repo.commit("tester")
        self.full()
        self.assertEqual(self.runs(), 2)

    def test_an_acceptance_change_alongside_a_plan_edit_invalidates_the_gate(self):
        self.c.st["base"] = self.repo.head()
        with self.repo.path("plans/f/commands.md").open("a", encoding="utf-8") as commands:
            commands.write('Lint: `"%s" -m compileall -q plans/f`\n' % sys.executable)
        self.repo.commit("lint the plan's Python files")
        self.assertIsNone(self.full()[0])
        folder = self.repo.path("plans/f/acceptance")
        folder.mkdir()
        (folder / "test_a.py").write_text("def missing_colon()\n    pass\n", encoding="utf-8")
        self.repo.path("plans/f/map.md").write_text("# Updated map\n", encoding="utf-8")
        self.repo.commit("update acceptance and map")
        self.assertEqual(self.full()[0], "gate (full)")
        self.assertEqual(self.runs(), 2)
        self.assertEqual(self.c.st["gate_green"], "")
        self.assertNotIn("MET (conductor)", gatenote.gate_note(self.c, self.repo.head()))

    def test_moving_a_test_across_the_acceptance_boundary_invalidates_both_directions(self):
        outer = self.repo.path("plans/f/acceptance-notes.py")
        inner = self.repo.path("plans/f/acceptance/test.py")
        outer.write_text("# a test", encoding="utf-8")
        inner.parent.mkdir()
        self.repo.commit("start outside")
        self.full()
        outer.rename(inner)
        self.repo.commit("move in")
        self.full()
        inner.rename(outer)
        self.repo.commit("move out")
        self.full()
        self.assertEqual(self.runs(), 3)

    def test_a_commit_of_plan_and_code_files_runs_again(self):
        self.full()
        self.repo.path("plans/f/map.md").write_text("# Map\n", encoding="utf-8")
        self.repo.path("a.txt").write_text("a\n", encoding="utf-8")
        self.repo.commit("both")
        self.full()
        self.assertEqual(self.runs(), 2)

    def test_an_unknown_green_commit_runs_again(self):
        self.full()
        commit, _, digest = self.c.st["gate_green"].partition(" ")
        self.c.st["gate_green"] = "0" * 40 + " " + digest
        self.full()
        self.assertEqual(self.runs(), 2)

    def test_an_untracked_file_runs_again(self):
        self.full()
        self.repo.path("new.txt").write_text("a\n", encoding="utf-8")
        self.full()
        self.assertEqual(self.runs(), 2)

    def test_a_green_run_on_a_dirty_tree_is_not_recorded_so_the_clean_tree_runs(self):
        extra = self.repo.path("new.txt")
        extra.write_text("a\n", encoding="utf-8")
        self.full()
        self.assertEqual(self.c.get("gate_green"), "")
        extra.unlink()  # the dirty change is discarded: the clean tree never ran
        self.c.events = []
        self.full()
        self.assertEqual(self.runs(), 2)
        self.assertNotIn("GATE-SKIP-UNCHANGED", " ".join(self.c.events))

    def test_a_dirty_green_run_clears_an_older_key(self):
        self.full()
        self.assertTrue(self.c.get("gate_green"))
        self.repo.path("new.txt").write_text("a\n", encoding="utf-8")
        self.full()
        self.assertEqual(self.c.get("gate_green"), "")

    def test_a_modified_tracked_file_runs_again(self):
        self.full()
        self.repo.path("plans/f/spec.md").write_text("# Spec\nchanged\n", encoding="utf-8")
        self.full()
        self.assertEqual(self.runs(), 2)

    def test_a_change_to_commands_runs_again(self):
        self.full()
        self.commands("exit(0)")
        self.full()
        self.assertEqual(self.runs(), 2)

    def test_a_different_changed_list_runs_again(self):
        first = self.repo.head()
        self.repo.path("a.txt").write_text("a\n", encoding="utf-8")
        self.repo.commit("work")
        self.c = Handle(base=first)
        self.full()
        self.assertEqual(self.runs(), 1)
        self.c.st["base"] = self.repo.head()  # nothing changed since this base: another set at the same commit
        self.full()
        self.assertEqual(self.runs(), 2)
        self.full()
        self.assertEqual(self.runs(), 2)

    def test_a_failed_run_in_between_makes_the_next_run_happen(self):
        self.full()
        self.commands("import sys; sys.exit(1)")
        self.repo.commit("red")
        self.repo.git("reset", "-q", "--hard", "HEAD~1")  # back at the green commit and commands text
        self.assertEqual(self.full(), (None, "", []))  # skipped: still green here
        self.assertEqual(self.runs(), 1)
        self.c.st["gate_green"] = ""  # what a failed run leaves
        self.full()
        self.assertEqual(self.runs(), 2)

    def test_a_failed_full_run_clears_the_key(self):
        self.full()
        self.commands("import sys; sys.exit(1)")
        self.repo.commit("red")
        self.assertEqual(self.full()[0], "gate (full)")
        self.assertEqual(self.c.st["gate_green"], "")
        self.assertEqual(self.full()[0], "gate (full)")
        self.assertEqual(self.runs(), 3)

    def test_a_quick_run_does_not_satisfy_a_full_run_and_does_not_touch_the_key(self):
        self.commands("pass", quick="pass")
        self.repo.commit("quick")
        self.assertEqual(buildchecks.Gate(quick=True).run(self.c)[0], None)
        self.assertEqual(self.c.st.get("gate_green", ""), "")
        self.full()
        self.assertEqual(self.runs(), 2)
        key = self.c.st["gate_green"]
        buildchecks.Gate(quick=True).run(self.c)
        self.assertEqual(self.runs(), 3)  # a quick run is never skipped
        self.assertEqual(self.c.st["gate_green"], key)

    def test_the_testers_gate_then_the_checkpoints_runs_the_suite_once(self):
        tester = Handle()
        self.full(tester)
        checkpoint = Handle()
        checkpoint.st = tester.st  # one run state
        self.assertEqual(self.full(checkpoint), (None, "", []))
        self.assertEqual(self.runs(), 1)
        self.assertEqual([e for e in checkpoint.events if e.startswith("GATE")],
                         ["GATE-SKIP-UNCHANGED " + self.repo.head()[:12]])


if __name__ == "__main__":
    unittest.main()
