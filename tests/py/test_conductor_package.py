"""The conductor is the package skywrights/conductor/: packaged, parseable on Python 3.9, and importable
by the names its callers use."""

import ast
import re
import sys
import unittest

from helpers import ROOT

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

PACKAGE = ROOT / "skywrights" / "conductor"
NAMES = ("Conductor", "Stop", "NoPhase", "followups_only", "section_after", "demote", "owner_hash")
PLANNER = ("plan_prompt", "plan_review_prompt", "plan_accept", "plan_scouts", "plan_scout_prompt",
           "consult_prompt", "brainstorm_prompt")


def listed_packages():
    """The names in pyproject.toml's `packages = [...]` (tomllib is Python 3.11+, the floor is 3.9)."""
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    block = re.search(r"(?ms)^packages = \[(.*?)\]", text)
    return set(re.findall(r'"([^"]+)"', block.group(1))) if block else set()


class ConductorPackage(unittest.TestCase):
    def test_the_old_module_is_gone(self):
        self.assertFalse((ROOT / "skywrights" / "conductor.py").exists())
        self.assertTrue((PACKAGE / "__init__.py").is_file())

    def test_every_package_folder_is_listed_in_pyproject(self):
        folders = sorted(p.parent for p in PACKAGE.rglob("__init__.py") if "__pycache__" not in p.parts)
        self.assertTrue(folders, "no package under %s" % PACKAGE)
        names = {".".join(f.relative_to(ROOT).parts) for f in folders}
        for name in ("skywrights.conductor", "skywrights.conductor.policy", "skywrights.conductor.phases",
                     "skywrights.conductor.schedulers"):
            self.assertIn(name, names)
        missing = names - listed_packages()
        self.assertEqual(missing, set(), "pyproject.toml does not list %s" % sorted(missing))

    def test_every_module_parses_as_python_3_9(self):
        files = sorted(p for p in PACKAGE.rglob("*.py") if "__pycache__" not in p.parts)
        self.assertTrue(files)
        for path in files:
            with self.subTest(path=path.relative_to(ROOT).as_posix()):
                ast.parse(path.read_text(encoding="utf-8"), str(path), feature_version=(3, 9))

    def test_ratchet(self):
        facade = PACKAGE / "facade.py"
        self.assertTrue(facade.is_file(), "no %s" % facade.relative_to(ROOT).as_posix())
        files = sorted(p for p in PACKAGE.rglob("*.py") if "__pycache__" not in p.parts)
        for path in files:
            name = path.relative_to(ROOT).as_posix()
            limit = 300 if path == facade else 400
            with self.subTest(path=name):
                lines = len(path.read_text(encoding="utf-8").splitlines())
                self.assertLess(lines, limit, "%s has %d lines, the limit is under %d" % (name, lines, limit))

    def test_the_names_callers_use_import_from_the_package(self):
        import skywrights.conductor as conductor
        import skywrights.conductor.errors as errors

        for name in NAMES:
            self.assertTrue(hasattr(conductor, name), name)
        self.assertIs(errors.Stop, conductor.Stop)
        self.assertIs(errors.NoPhase, conductor.NoPhase)

    def test_the_planner_has_the_seven_commands(self):
        from skywrights.conductor import facade, planning

        for name in PLANNER:
            self.assertTrue(callable(getattr(planning.Planner, name, None)), name)
            self.assertTrue(callable(getattr(facade.Conductor, name, None)), name)


if __name__ == "__main__":
    unittest.main()
