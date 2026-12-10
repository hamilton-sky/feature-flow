"""The step handlers of the interpreter, found by `(scope, type)`.

Every module in this package may define `HANDLES = {(scope, type): function}`; the registry is built by
importing them all, so a later ticket adds a module and edits no registry. Scope is "pre_plan", "run" or
"ticket". A handler is called as `function(c, step, ctx)` and returns None or a `Result`.
`_default` registers a no-op for every pair this feature does not move; an entry from any other module
replaces it, and two other modules claiming the same pair is an import error.
"""

import importlib
from pathlib import Path

from feature_flow.conductor.handlers._result import Result  # noqa: F401  (re-exported for handlers)


def _build():
    merged, owner = {}, {}
    modules = [path.stem for path in Path(__file__).parent.glob("*.py")
               if path.stem == "_default" or not path.stem.startswith("_")]
    for name in sorted(modules, key=lambda item: (item != "_default", item)):
        handles = getattr(importlib.import_module("%s.%s" % (__name__, name)), "HANDLES", {})
        for key, function in handles.items():
            if key in merged and name != "_default" and owner[key] != "_default":
                raise ImportError("handlers %s and %s both handle %s" % (owner[key], name, key))
            merged[key], owner[key] = function, name
    return merged


HANDLERS = _build()
