"""Check that the Python files in the folders or files given import only the standard library.

Usage: python3 tests/stdlib_imports.py <folder or .py file>...
Reads each file with ast and looks at the import statements that are direct children of the module, so a
docstring line that starts with the word import or from is not taken for one. Prints one line per foreign
import (path:line: statement) and exits 1, or prints "stdlib only: N files" and exits 0."""

import ast
import sys
from pathlib import Path

ALLOWED = frozenset((
    "skywrights os sys re subprocess hashlib pathlib argparse bisect secrets time datetime shlex typing dataclasses "
    "__future__ json textwrap tempfile shutil enum difflib stat traceback fnmatch contextlib contextvars html importlib math "
    "http socket socketserver copy functools graphlib itertools collections io uuid tarfile").split())


def files(args):
    for arg in args:
        path = Path(arg)
        if path.is_dir():
            yield from sorted(p for p in path.rglob("*.py") if "__pycache__" not in p.parts)
        else:
            yield path


def foreign(path):
    """The problem lines of one file: foreign top-level imports, or the parse error."""
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), str(path))
    except (SyntaxError, ValueError, OSError) as error:
        return ["%s: cannot parse: %s" % (path, error)]
    bad = []
    for node in tree.body:
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = [] if node.level > 0 else [node.module or ""]
        else:
            continue
        if any(name.split(".")[0] not in ALLOWED for name in names):
            bad.append("%s:%d: %s" % (path, node.lineno, ast.unparse(node)))
    return bad


def main(argv):
    if not argv:
        print("usage: stdlib_imports.py <folder or .py file>...")
        return 2
    count, problems = 0, []
    for path in files(argv):
        count += 1
        problems += foreign(path)
    if problems:
        print("\n".join(problems))
        return 1
    print("stdlib only: %d files" % count)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
