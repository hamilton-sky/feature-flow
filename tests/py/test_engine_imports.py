"""The engine entries (command, run, drive, retro) import and start without the optional modules.

Each optional module is blocked in a fresh interpreter by a meta-path finder that raises ModuleNotFoundError for
it and everything under it, as an install that lacks the file would. A static check reads the entries' own
module-level imports, so a later edit that puts an optional module back on the import path fails here at once.
"""

import ast
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from helpers import ROOT

PACKAGE = ROOT / "skywrights"
ENTRIES = ("skywrights.command", "skywrights.commands.run", "skywrights.commands.drive",
           "skywrights.commands.retro")
OPTIONAL = ("skywrights.pages", "skywrights.commands.install", "skywrights.commands.uninstall", "skywrights.commands.migrate",
            "skywrights.commands.importer", "skywrights.commands.evaluate", "skywrights.commands.report",
            "skywrights.commands.blocks", "skywrights.commands.block_api", "skywrights.commands.block_mcp",
            "skywrights.commands.block_mcp_write", "skywrights.commands.publish",
            "skywrights.commands.launch_providers", "skywrights._forkboard")

BLOCKER = """
import sys
BLOCKED = %r


class Blocker:
    def find_spec(self, name, path=None, target=None):
        if any(name == b or name.startswith(b + ".") for b in BLOCKED):
            raise ModuleNotFoundError("blocked: " + name, name=name)


sys.meta_path.insert(0, Blocker())
sys.path.insert(0, %r)
"""
ENTER = """
import importlib
for name in %r:
    importlib.import_module(name)
"""
MAIN = """
import runpy
sys.argv = ["skywrights"] + %r
runpy.run_module("skywrights", run_name="__main__")
"""


def probe(blocked, body, cwd=None):
    code = BLOCKER % (tuple(blocked), str(ROOT)) + body
    return subprocess.run([sys.executable, "-I", "-c", code], cwd=cwd, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, universal_newlines=True)


def module_file(name):
    path = ROOT.joinpath(*name.split("."))
    if path.with_suffix(".py").is_file():
        return path.with_suffix(".py")
    return path / "__init__.py" if (path / "__init__.py").is_file() else None


def module_level_imports(path):
    """The skywrights modules a file imports when it is imported, not counting imports inside functions."""
    found = set()

    def visit(body):
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            if isinstance(node, ast.Import):
                found.update(a.name for a in node.names)
            elif isinstance(node, ast.ImportFrom):
                base = node.module or ""
                found.add(base)
                found.update(base + "." + a.name for a in node.names)
            for field in ("body", "orelse", "finalbody"):
                visit(getattr(node, field, []))
            for handler in getattr(node, "handlers", []):
                visit(handler.body)
    visit(ast.parse(path.read_text(encoding="utf-8")).body)
    return {n for n in found if n == "skywrights" or n.startswith("skywrights.")}


def closure(entries):
    """Every skywrights module the entries reach through module-level imports, parents' __init__ included."""
    seen, todo = {}, list(entries)
    while todo:
        name = todo.pop()
        path = module_file(name)
        if name in seen or path is None:
            continue
        seen[name] = path
        parts = name.split(".")
        todo += [".".join(parts[:i]) for i in range(1, len(parts))]
        todo += sorted(module_level_imports(path))
    return seen


class EngineImports(unittest.TestCase):
    def test_each_entry_imports_with_one_optional_module_missing(self):
        for blocked in OPTIONAL:
            with self.subTest(blocked=blocked):
                done = probe([blocked], ENTER % (ENTRIES,))
                self.assertEqual(done.returncode, 0, done.stderr)

    def test_the_entries_import_with_every_optional_module_missing(self):
        done = probe(OPTIONAL, ENTER % (ENTRIES,))
        self.assertEqual(done.returncode, 0, done.stderr)

    def test_version_and_usage_work_with_every_optional_module_missing(self):
        done = probe(OPTIONAL, MAIN % (["--version"],))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("skywrights", done.stdout)
        done = probe(OPTIONAL, MAIN % (["--help"],))
        self.assertEqual((done.returncode, "usage: skywrights" in done.stderr + done.stdout), (0, True))
        done = probe(OPTIONAL, MAIN % ([],))
        self.assertEqual(done.returncode, 2)
        self.assertIn("usage: skywrights", done.stderr)

    def test_a_command_whose_module_is_missing_says_so(self):
        for blocked, argv in (("skywrights.commands.importer", ["import", "tasks.md", "f"]),
                              ("skywrights.commands.install", ["install", "--dry-run"]),
                              ("skywrights.commands.uninstall", ["uninstall"]),
                              ("skywrights.commands.report", ["report", "f"]),
                              ("skywrights.commands.evaluate", ["eval", "f"]),
                              ("skywrights.pages", ["view", "f"])):
            with self.subTest(command=argv[0]):
                done = probe([blocked], MAIN % (argv,))
                self.assertEqual(done.returncode, 2, done.stderr)
                self.assertIn("needs the full Skywrights install", done.stderr)

    def test_a_missing_publish_still_verifies_but_will_not_draft(self):
        argv = ["publish", "f", "--delivery-id", "d", "--revision", "r", "--baseline", "b", "--attempt", "1", "--draft"]
        done = probe(["skywrights.commands.publish"], MAIN % (argv,))
        self.assertEqual(done.returncode, 12, done.stderr)
        self.assertIn("--draft needs the full Skywrights install", done.stderr)

    def test_a_missing_provider_module_leaves_subagent_and_fake_launchers(self):
        body = ENTER % (("skywrights.commands.launch",),) + """
from skywrights.commands import launch
assert launch.get("subagent").name == "subagent" and launch.get("fake:x.py").name == "fake"
try:
    launch.get("claude")
except ValueError as err:
    assert "full Skywrights install" in str(err)
else:
    raise SystemExit("claude launcher loaded")
"""
        done = probe(["skywrights.commands.launch_providers"], body)
        self.assertEqual(done.returncode, 0, done.stderr)

    def test_fix_planning_finds_its_template_without_the_importer(self):
        body = ENTER % (("skywrights.commands.fixer", "skywrights.commands.run_planning"),) + """
from pathlib import Path
from skywrights.commands import fixer
from skywrights.infra.paths import guides_home
text = open(sys.argv[1], encoding="utf-8").read()
top = Path(sys.argv[2])
built = fixer.build(text, "bug", top, "plans", guides_home(top))
assert not isinstance(built, str), built
files, carried = built
assert "Build:" in files["commands.md"] and "Smoke:" in files["commands.md"], files["commands.md"]
assert "tasks/01-fix-csv-export-drops-the-last-row.md" in files, sorted(files)
"""
        diagnosis = ("# Fix: CSV export drops the last row\n\nRepro: `python -c \"import sys; sys.exit(0)\"`\n"
                     "Touches: app/export/csv.py, tests/test_csv.py\nCause: write_rows stops one short.\n"
                     "Fix: loop over every row.\n\n## Evidence\n\n1 failed: expected 3 lines, got 2\n")
        with tempfile.TemporaryDirectory() as folder:
            note = Path(folder) / "diagnosis.md"
            note.write_text(diagnosis, encoding="utf-8")
            code = BLOCKER % (OPTIONAL, str(ROOT)) + body
            done = subprocess.run([sys.executable, "-I", "-c", code, str(note), folder], stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(done.returncode, 0, done.stderr)


class EntryClosure(unittest.TestCase):
    def test_no_entry_reaches_an_optional_module_at_import_time(self):
        reached = closure(ENTRIES)
        for name in sorted(reached):
            for optional in OPTIONAL:
                with self.subTest(module=name, optional=optional):
                    self.assertFalse(name == optional or name.startswith(optional + "."),
                                     "%s is imported at module level by an engine entry" % name)

    def test_the_closure_search_finds_what_it_should(self):
        reached = closure(ENTRIES)
        for name in ("skywrights.infra.runner", "skywrights.infra.paths", "skywrights.commands.log_summary",
                     "skywrights.commands.launch"):
            self.assertIn(name, reached)
        self.assertIn("skywrights.plan.templates", closure(["skywrights.commands.fixer"]))


if __name__ == "__main__":
    unittest.main()
