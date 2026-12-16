"""Block Flow finds the plan under the worktree however the folder is spelled."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from helpers import ROOT

sys.path.insert(0, str(ROOT))

from feature_flow.conductor import block_admission
from feature_flow.conductor.errors import Stop


class PlanPathTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.top = self.tmp / "repo"
        (self.top / "plans" / "f").mkdir(parents=True)

    def test_the_plain_spelling_works(self):
        c = SimpleNamespace(top=self.top, plan=self.top / "plans" / "f")
        self.assertEqual(block_admission.plan_path(c), "plans/f")

    @unittest.skipUnless(hasattr(os, "symlink"), "needs links")
    def test_another_spelling_of_the_same_worktree_works(self):
        alias = self.tmp / "alias"
        try:
            alias.symlink_to(self.top, target_is_directory=True)
        except OSError:
            self.skipTest("cannot make links here")
        c = SimpleNamespace(top=self.top, plan=alias / "plans" / "f")
        self.assertEqual(block_admission.plan_path(c), "plans/f")

    @unittest.skipUnless(hasattr(os, "symlink"), "needs links")
    def test_a_link_inside_the_worktree_is_refused(self):
        try:
            (self.top / "linked").symlink_to(self.top / "plans", target_is_directory=True)
        except OSError:
            self.skipTest("cannot make links here")
        c = SimpleNamespace(top=self.top, plan=self.top / "linked" / "f")
        with self.assertRaisesRegex(Stop, "without symlinks"):
            block_admission.plan_path(c)

    def test_a_plan_outside_the_worktree_is_refused(self):
        other = self.tmp / "other"
        other.mkdir()
        c = SimpleNamespace(top=self.top, plan=other)
        with self.assertRaisesRegex(Stop, "inside the current worktree"):
            block_admission.plan_path(c)

    def test_dot_dot_is_refused(self):
        c = SimpleNamespace(top=self.top, plan=self.top / "plans" / ".." / "plans" / "f")
        with self.assertRaisesRegex(Stop, "without symlinks"):
            block_admission.plan_path(c)


if __name__ == "__main__":
    unittest.main()
