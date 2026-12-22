"""Walk the steps of a mode's program through their handlers.

`program_for(c)` compiles the mode's template (plan/mode_steps.py). `walk(c, scope, ctx)` runs the steps of one
scope in program order and returns the first `Result`.

The one plugin hook is `extend(program, mode)` of an installed module named `skywrights_flows` (docs/plugins.md): the
core runs the same without it.
"""

import importlib
from functools import lru_cache

from skywrights.conductor.errors import Stop
from skywrights.conductor.handlers import HANDLERS
from skywrights.plan import mode_steps
from skywrights.plan.step_program import compile_program

PLUGIN = "skywrights_flows"
_SCOPES = {"pre_plan": "pre_plan", "run": "run_steps", "ticket": "ticket_steps"}


@lru_cache(maxsize=None)
def plugin():
    """The installed `skywrights_flows` module, or None. A miss is remembered for the process."""
    try:
        return importlib.import_module(PLUGIN)
    except ModuleNotFoundError as err:
        if err.name != PLUGIN:
            raise
        return None


def program_for(c):
    mode = c.settings.mode or "fix"
    program = compile_program(mode_steps.mode_flow_v3(mode))
    found = plugin()
    return program if found is None else found.extend(program, mode)


def walk(c, scope, ctx, *, program=None):
    """Call the handler of each step of `scope`; return the first Result, or None when all pass."""
    if program is None:
        program = program_for(c)
    steps = getattr(program, _SCOPES[scope])
    for step in steps:
        if (scope, step["type"]) not in HANDLERS:
            raise Stop("step %s has no handler for type %s" % (step["id"], step["type"]))
    for step in steps:
        result = HANDLERS[(scope, step["type"])](c, step, ctx)
        if result is None:
            continue
        return result
    return None
