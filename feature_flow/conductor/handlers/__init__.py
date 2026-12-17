"""Step handlers keyed by (scope, type). Unknown pairs fail closed in the interpreter."""

import importlib
from pathlib import Path

from feature_flow.conductor.handlers._result import Result

__all__ = ["HANDLERS", "Result"]


def _build():
    merged, owner = {}, {}
    for name in sorted(path.stem for path in Path(__file__).parent.glob("*.py") if not path.stem.startswith("_")):
        handles = getattr(importlib.import_module("%s.%s" % (__name__, name)), "HANDLES", {})
        for key, function in handles.items():
            if key in merged:
                raise ImportError("handlers %s and %s both handle %s" % (owner[key], name, key))
            merged[key], owner[key] = function, name
    return merged


HANDLERS = _build()
