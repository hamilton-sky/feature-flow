"""The ticket steps that run a script: the smoke, the gate and the built-in checks.

Each handler calls the check `buildchecks` already has for its step and applies the same conditions its
`pipeline` does (the gate on, a checkpointed gate), so a flow in the template's order runs exactly as before.
`ctx["stage"]` says when the walk runs: "start" (the smoke, before the ticket is handed out) or "judge" (the
gate and the checks, after the build). A failure is stored in `ctx["failed"]` as (source, report) and returned
as a `Result`, which ends the walk; a pass adds its notes to `ctx["notes"]` and goes on. A `run_check` with a
registered check id is not built in: it keeps going through `block_runtime.routed_check`.
"""

from feature_flow.conductor import buildchecks, guards
from feature_flow.conductor.handlers._result import Result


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
    if c.checkpointing():
        check = buildchecks.Gate(quick=True) if c.has_quick() else None
    else:
        check = buildchecks.Gate() if c.gate_on else None
    return _run(c, step, ctx, check if ctx.get("gate", True) else None)


def _built_in(c, step, ctx):
    """The check of a built-in id, or None when it does not apply to this ticket; the id's own condition."""
    kind = step["inputs"].get("check_id")
    if kind == "floor-guard":
        return buildchecks.FloorGuard()
    if kind == "footprint":
        return buildchecks.Footprint()
    if kind == "test-first":
        return buildchecks.TestFirst() if c.checkpointing() or c.gate_on else None
    if c.checkpointing() or not c.gate_on:  # done-when and ticket-acceptance: the checkpoint runs them
        return None
    return {"done-when": buildchecks.DoneWhen, "ticket-acceptance": buildchecks.TicketAcceptance}[kind]()


def _check(c, step, ctx):
    if ctx.get("stage") != "judge" or step["inputs"].get("check_id") not in buildchecks.BUILT_IN:
        return None
    return _run(c, step, ctx, _built_in(c, step, ctx))


HANDLES = {("ticket", "command"): _smoke, ("ticket", "gate"): _gate, ("ticket", "run_check"): _check}
