"""tests/stdlib_imports.py: reads real top-level imports, not lines that look like them."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from helpers import ROOT

HELPER = ROOT / "tests" / "stdlib_imports.py"
ALLOWED = ("feature_flow os sys re subprocess hashlib pathlib argparse secrets time datetime shlex typing "
           "dataclasses __future__ json textwrap tempfile shutil enum difflib stat traceback fnmatch contextlib "
           "html importlib math http socket socketserver copy functools graphlib itertools io uuid").split()


class StdlibImports(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def run_on(self, source, name="mod.py"):
        path = self.dir / name
        path.write_text(source, encoding="utf-8")
        done = subprocess.run([sys.executable, str(HELPER), str(self.dir)], capture_output=True, text=True)
        return done.returncode, done.stdout

    def test_docstring_lines_are_not_flagged(self):
        rc, out = self.run_on('"""Notes.\nimport numpy\nfrom nothing import x\n"""\nimport os\n')
        self.assertEqual(rc, 0, out)
        self.assertIn("stdlib only: 1 files", out)

    def test_a_real_foreign_import_is_flagged_with_its_line(self):
        rc, out = self.run_on('import os\nimport numpy\n')
        self.assertEqual(rc, 1)
        self.assertIn("mod.py:2: import numpy", out)

    def test_a_foreign_from_import_is_flagged(self):
        rc, out = self.run_on('from nothing import x\n')
        self.assertEqual(rc, 1)
        self.assertIn("mod.py:1: from nothing import x", out)

    def test_relative_and_allowed_imports_pass(self):
        source = "".join("import %s\n" % m for m in ALLOWED) + "from . import sibling\nfrom .pkg import thing\n"
        rc, out = self.run_on(source)
        self.assertEqual(rc, 0, out)

    def test_a_syntax_error_fails(self):
        rc, out = self.run_on("def broken(:\n")
        self.assertEqual(rc, 1)
        self.assertIn("mod.py: cannot parse", out)

    def test_a_single_file_argument_works(self):
        path = self.dir / "one.py"
        path.write_text("import os\n", encoding="utf-8")
        done = subprocess.run([sys.executable, str(HELPER), str(path)], capture_output=True, text=True)
        self.assertEqual((done.returncode, done.stdout.strip()), (0, "stdlib only: 1 files"))


if __name__ == "__main__":
    unittest.main()
