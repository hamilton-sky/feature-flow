"""Compile a valid Block Flow version 3 document into a program the interpreter walks.

Pure: no I/O. The pre-plan steps come before `build-approved`, the run-level steps after it in the
topological order of `needs` (ties by document position), and the ticket steps are the ids named by
`tickets.inputs.steps`. A tester with `after_ticket` is a hook of the ticket loop, not a run-level step.
Every step keeps its dict, so a handler reads its inputs from it.
"""

from dataclasses import dataclass, field

_APPROVAL = "build-approved"
_NESTED = ("then", "otherwise", "steps")


@dataclass(frozen=True)
class Program:
    pre_plan: tuple = ()
    run_steps: tuple = ()
    ticket_steps: tuple = ()
    hooks: dict = field(default_factory=dict)  # ticket number -> tester steps run after that ticket
    approved: bool = False  # set by the interpreter when a version 3 flow is approved for the run


def _owned(steps):
    """Ids a container step runs: a `when` branch, a ticket loop or a parallel group. Not top-level."""
    found = set()
    for step in steps:
        if step["id"] == _APPROVAL:
            continue
        inputs = step.get("inputs", {})
        for key in _NESTED:
            found.update(name for name in inputs.get(key, ()) if isinstance(name, str))
    return found


def _ordered(steps):
    """Topological order of `needs` among these steps, the earliest in the document first among ready ones."""
    names = {step["id"] for step in steps}
    pending = list(steps)
    done = set()
    result = []
    while pending:
        ready = next((step for step in pending
                      if all(need in done or need not in names for need in step.get("needs", ()))), None)
        if ready is None:
            raise ValueError("steps %s depend on each other" % ", ".join(step["id"] for step in pending))
        pending.remove(ready)
        done.add(ready["id"])
        result.append(ready)
    return result


def compile_program(flow):
    """Return the Program of a valid version 3 flow."""
    steps = flow["steps"]
    owned = _owned(steps)
    top = [step for step in steps if step["id"] not in owned]
    position = next((i for i, step in enumerate(top) if step["id"] == _APPROVAL), None)
    before = top if position is None else top[:position]
    after = [] if position is None else top[position + 1:]
    hooks = {}
    run = []
    for step in after:
        if step["type"] == "tester" and "after_ticket" in step.get("inputs", {}):
            hooks.setdefault(step["inputs"]["after_ticket"], []).append(step)
        else:
            run.append(step)
    by_id = {step["id"]: step for step in steps}
    loop = next((step for step in steps if step["type"] == "for_each_ticket"), None)
    ticket = tuple(by_id[name] for name in loop["inputs"]["steps"]) if loop else ()
    return Program(tuple(before), tuple(_ordered(run)), ticket,
                   {number: tuple(found) for number, found in hooks.items()})
