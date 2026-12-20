"""tests/shard.py: the shards cover every test file once, and `all` runs them side by side, apart."""

import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

import helpers


def load():
    spec = importlib.util.spec_from_file_location("flow_shard", str(helpers.ROOT / "tests" / "shard.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Shards(unittest.TestCase):
    def setUp(self):
        self.shard = load()

    def test_every_test_file_is_in_exactly_one_shard(self):
        files = sorted(p.stem for p in (helpers.ROOT / "tests" / "py").glob("test_*.py"))
        for n in (1, 4, 6, 8, 9, 27):
            dealt = [name for part in self.shard.shards(n) for name in part]
            self.assertEqual(sorted(dealt), files)

    def test_timing_uses_checkout_imports_and_preserves_weights_on_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            suite = root / "tests" / "py"
            suite.mkdir(parents=True)
            shutil.copy(self.shard.__file__, suite.parent / "shard.py")
            (root / "checkout_module.py").write_text("value = 42\n")
            (suite / "helpers.py").write_text("expected = 42\n")
            test = suite / "test_imports.py"
            test.write_text("import unittest, checkout_module, helpers\n"
                            "class Check(unittest.TestCase):\n"
                            "    def test_value(self):\n"
                            "        self.assertEqual(checkout_module.value, helpers.expected)\n")
            command = [sys.executable, "tests/shard.py", "time", "1"]
            subprocess.run(command, cwd=root, capture_output=True, check=True)
            timing = suite / "timings.json"
            previous = timing.read_bytes()
            self.assertEqual(list(json.loads(previous)), ["test_imports"])
            test.write_text("raise ImportError('missing fixture')\n")
            failed = subprocess.run(command, cwd=root, capture_output=True, text=True)
            self.assertEqual(failed.returncode, 1)
            self.assertIn("test_imports", failed.stdout)
            self.assertEqual(timing.read_bytes(), previous)

    def run_all(self, script, n=3):
        said = []

        def command(k, total, verbose):
            return [sys.executable, "-c", script, str(k)]
        code = self.shard.every(n, False, say=said.append, command=command)
        return code, "\n".join(said)

    def test_all_passes_when_every_shard_passes(self):
        code, said = self.run_all("import sys; print('shard', sys.argv[1])")
        self.assertEqual(code, 0, said)
        self.assertIn("shards: all 3 passed in ", said)
        for k in (1, 2, 3):
            self.assertIn("shard %d of 3 passed in " % k, said)

    def test_one_failed_shard_fails_all_and_shows_its_output(self):
        code, said = self.run_all("import sys; print('out of', sys.argv[1]); sys.exit(sys.argv[1] == '2')")
        self.assertEqual(code, 1)
        self.assertIn("shard 2 of 3 FAILED in ", said)
        self.assertIn("out of 2", said)
        self.assertNotIn("out of 1", said)
        self.assertIn("shards: 1 of 3 failed (2) in ", said)

    def test_each_shard_has_its_own_temp_folder(self):
        script = ("import os, sys, tempfile; d = tempfile.gettempdir();"
                  "sys.exit(not (os.path.isdir(d) and os.environ['TMP'] == os.environ['TEMP'] == d))")
        said, seen = [], []
        real = subprocess.Popen

        def watch(args, **kw):
            seen.append(kw["env"]["TMPDIR"])
            return real(args, **kw)
        with mock.patch.object(self.shard.subprocess, "Popen", watch):
            code = self.shard.every(3, False, say=said.append, command=lambda k, n, v: [sys.executable, "-c", script])
        self.assertEqual(code, 0, said)
        self.assertEqual(len(set(seen)), 3, seen)
        self.assertFalse(any(Path(d).exists() for d in seen), "the temp folders are left behind")

    def test_groups_deal_every_shard_once_and_pass_through_failures(self):
        for groups, workers in ((3, 2), (3, 3), (9, 3), (2, 4)):
            assigned = []

            def record(n, verbose, *, command, **kwargs):
                self.assertEqual(n, workers)
                for worker in range(1, n + 1):
                    args = command(worker, n, verbose)
                    self.assertEqual(args[3:], [str(groups * workers), "-v"])
                    assigned.append(int(args[2]))
                return 1

            with self.subTest(groups=groups, workers=workers), mock.patch.object(self.shard, "every", record):
                for group in range(1, groups + 1):
                    self.assertEqual(self.shard.main(["group", str(group), str(groups), str(workers), "-v"]), 1)
                self.assertEqual(sorted(assigned), list(range(1, groups * workers + 1)))

    def test_bad_groups_are_a_usage_error(self):
        for args in ([], ["1", "2"], ["0", "2", "1"], ["3", "2", "2"], ["1", "2", "0"], ["1", "2", "x"]):
            self.assertEqual(self.shard.main(["group"] + args), 2)

    def test_bad_arguments_are_a_usage_error(self):
        for args in (["all", "0"], ["all", "x"], ["all", "2", "3"], ["5", "4"], []):
            self.assertEqual(self.shard.main(args), 2, args)


class Only(unittest.TestCase):
    def run_only(self, *args):
        result = subprocess.run([sys.executable, str(helpers.ROOT / "tests" / "shard.py"), "only"] + list(args),
                                cwd=str(helpers.ROOT), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                universal_newlines=True)
        return result.returncode, result.stdout

    def test_only_runs_just_the_named_file(self):
        code, out = self.run_only("-v", "tests/py/test_quick_fill.py")
        self.assertEqual(code, 0, out)
        self.assertIn("OK", out)
        self.assertIn("test_quick_fill", out)
        self.assertNotIn("test_gate", out)

    def test_only_takes_a_bare_file_name(self):
        code, out = self.run_only("test_quick_fill.py")
        self.assertEqual(code, 0, out)

    def test_only_rejects_a_path_that_is_not_a_test_file_of_tests_py(self):
        for bad in ("tests/py/helpers.py", "tests/py/test_nope.py", "feature_flow/cli.py"):
            code, out = self.run_only("tests/py/test_quick_fill.py", bad)
            self.assertEqual(code, 2, out)
            self.assertIn(bad, out)
            self.assertNotIn("Ran ", out)

    def test_only_with_no_file_is_a_usage_error(self):
        self.assertEqual(self.run_only()[0], 2)


if __name__ == "__main__":
    unittest.main()
