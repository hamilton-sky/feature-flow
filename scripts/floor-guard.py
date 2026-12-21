#!/usr/bin/env python3
"""The floor guard. usage: python3 scripts/floor-guard.py <feature> <NN> [base-commit]"""
import sys

if not (sys.flags.isolated or getattr(sys.flags, "safe_path", 0)):
    first = sys.path.pop(0)  # our own folder, out of the way: nothing in scripts/ may shadow a module
    import os

    own = os.path.dirname(os.path.realpath(__file__))
    if os.path.normcase(os.path.realpath(first or os.curdir)) != os.path.normcase(own):
        sys.path.insert(0, first)  # not our own folder (started some other way): put it back
sys.dont_write_bytecode = True  # never leave __pycache__ in the user's tree
import importlib.util
from pathlib import Path

here = Path(__file__).resolve().parent
for root in (here.parent, here.parent / ".skywrights"):
    if (root / "skywrights" / "__init__.py").is_file():
        break
else:
    sys.exit("skywrights package not found beside %s" % here)
pkg = root / "skywrights"  # loaded by path, so no folder joins sys.path
spec = importlib.util.spec_from_file_location(
    "skywrights", pkg / "__init__.py", submodule_search_locations=[str(pkg)])
sys.modules["skywrights"] = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sys.modules["skywrights"])
from skywrights.verify.floorguard import main

sys.exit(main())
