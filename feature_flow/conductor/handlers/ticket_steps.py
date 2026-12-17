"""The ticket steps that run a script: the smoke, the gate and the built-in checks.

The ticket steps run the checks selected by the build policy for the effective gate cadence.
`ctx["stage"]` says when the walk runs: "start" (the smoke, before the ticket is handed out) or "judge" (the
gate and the checks, after the build). A failure is stored in `ctx["failed"]` as (source, report) and returned
as a `Result`, which ends the walk; a pass adds its notes to `ctx["notes"]` and goes on. A `run_check` with a
registered check id is not built in: it keeps going through `block_runtime.routed_check`.
"""

from feature_flow.conductor import buildchecks, guards
from feature_flow.conductor.handlers._result import Result
from feature_flow.conductor.errors import Stop


def _approved(c, ctx):
    if "approved" not in ctx:
        from feature_flow.conductor import interpreter

        ctx["approved"] = interpreter.program_for(c).approved
    return ctx["approved"]


def _log(c, step, ctx):
    """BLOCK-STEP for a step that ran and passed, only under an approved version 3 flow (the walk logs a failure)."""
    if _approved(c, ctx):
        c.log("BLOCK-STEP %s" % step["id"])


def _smoke(c, step, ctx):
    if ctx.get("stage") != "start":
        return None
    guards.run_smoke(c)
    if _approved(c, ctx) and guards.smoke_command(c):
        c.log("BLOCK-STEP %s" % step["id"])
    return None


def _run(c, step, ctx, check):
    ctx.setdefault("reached", set()).add(step["id"])
    if check is None:
        return None
    source, report, notes = check.run(c)
    if source:
        ctx["failed"] = (source, report)
        return Result(source, True)
    ctx.setdefault("notes", []).extend(notes)
    _log(c, step, ctx)
    return None


def _gate(c, step, ctx):
    if ctx.get("stage") != "judge":
        return None
    # The scheduler runs the batch checkpoint when due. Replaying it here ran the
    # same ticket gate twice. Keep the fallback for a flow without a quick-gate.
    if step["id"] == "checkpoint" and ctx.get("has_ticket_gate"):
        return None
    return _run(c, step, ctx, ctx["due"].pop("gate", None))


def _check(c, step, ctx):
    if ctx.get("stage") != "judge" or step["inputs"].get("check_id") not in BUILT_IN:
        return None
    kind = step["inputs"]["check_id"]
    due = ctx["due"]
    if kind == "test-first":
        # Older mode projections omit these checks when their default cadence defers them.
        # Run checks newly due at this cadence before test-first, preserving explicit step order.
        for name in ctx["missing_behavior"]:
            source, report, notes = due.pop(name).run(c)
            if source:
                ctx["failed"] = (source, report)
                return Result(source)
            ctx["notes"].extend(notes)
    return _run(c, step, ctx, due.pop(kind, None))


def _boundary(c, step, ctx):
    # The scheduler applies the template's level-3 boundary after the diff is classified.
    if step["id"] != "boundary":
        raise Stop("unsupported ticket condition " + step["id"])


HANDLES = {("ticket", "when"): _boundary, ("ticket", "command"): _smoke, ("ticket", "gate"): _gate, ("ticket", "run_check"): _check}


BUILT_IN = ("floor-guard", "footprint", "done-when", "ticket-acceptance", "test-first")
FLOOR = ("floor-guard", "footprint", "test-first")


def judge(c, gate):
    """The checks of a build as the program's ticket steps run them, in the document's order: (source, report,
    notes) as `run` returns them. gate=False leaves the gate out, as `pipeline` does. A ticket that would end
    without reaching the floor steps stops, whatever the document says."""
    from feature_flow.conductor import interpreter

    program = interpreter.program_for(c)
    if not program.ticket_steps:  # explore has no ticket loop: its built-in checks run as before
        return buildchecks.run(c, buildchecks.pipeline(c, gate))
    due = buildchecks.required(c, gate)
    explicit = {step["inputs"].get("check_id") for step in program.ticket_steps if step["type"] == "run_check"}
    missing = [name for name in ("done-when", "ticket-acceptance") if name in due and name not in explicit]
    ctx = {"stage": "judge", "due": due, "missing_behavior": missing, "notes": [], "approved": program.approved,
           "has_ticket_gate": any(s["type"] == "gate" and s["id"] == "quick-gate" for s in program.ticket_steps)}
    interpreter.walk(c, "ticket", ctx, program=program)
    if "failed" in ctx:
        return ctx["failed"][0], ctx["failed"][1], []
    for name in FLOOR:
        if name not in ctx.get("reached", ()):
            raise Stop("Block Flow ticket step %s was not reached" % name)
    if due:
        raise Stop("Block Flow required ticket step %s was not reached" % next(iter(due)))
    return None, "", ctx["notes"]
