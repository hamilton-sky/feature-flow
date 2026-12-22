"""The run steps that give the session work around the tickets: the base gate, the tester, the checkpoint at the
end, the acceptance run, the fix tickets and the feature review.

Each handler wraps the call the scheduler made in that place before the order moved into the document. The walk
runs under a stage in `ctx["stage"]`: "before" (the tickets are about to be picked: the base gate and the tester),
"end" (no ticket is left: the last checkpoint, the acceptance run, the feature review), "accept-fail" (the acceptance
run failed: its fix tickets) and "review-fail" (the feature review failed: its fix tickets). A step the stage does not
name does nothing. `ctx["end"]` is the run's `EndOfRun`. A step that passes returns None; one whose line is handed out returns it as a `Result`.
A tester with `after_ticket` is not a run step: the `tickets` step hands it out once that ticket is resolved.
"""

from skywrights.conductor import checkpoint, guards
from skywrights.conductor.handlers._result import Result
from skywrights.plan import tickets


def lacks_gate(c, cadence):
    """True when the program has no run gate of this cadence. The plan's `Gate:` line and the base gate still ask for
    the checkpoint and the base gate in a mode whose template has none, so the scheduler runs them itself then."""
    from skywrights.conductor import interpreter

    return not any(step["type"] == "gate" and step["inputs"].get("cadence") == cadence
                   for step in interpreter.program_for(c).run_steps)


def _tester(c, step, ctx):
    if ctx.get("stage") != "before":
        return None
    line = ctx["end"].tester()
    if line is None:
        return None
    return Result(line, False)


def _tickets(c, step, ctx):
    """The loop's place in the order: a tester that waits for a ticket is handed out here once it is resolved."""
    if ctx.get("stage") != "before":
        return None
    from skywrights.conductor import interpreter

    for number, hooked in interpreter.program_for(c).hooks.items():
        path = checkpoint.ticket_path(c, number)
        if path is None or tickets.status(path) not in tickets.DONE:
            continue
        for hook in hooked:
            result = _tester(c, hook, ctx)
            if result is not None:
                return result
    return None


def _gate(c, step, ctx):
    cadence, stage = step["inputs"].get("cadence"), ctx.get("stage")
    if stage == "before" and cadence == "each" and ctx.get("base_due"):
        guards.before_ticket(c, ctx.get("busy", ()), only=("base",))  # before the tester too: its tests are judged by the gate
    elif stage == "end" and cadence == "end" and checkpoint.due(c, at_end=True):
        if checkpoint.run(c) == checkpoint.REOPENED:
            return Result(ctx["end"].scheduler.resume(), False)
    return None


def _acceptance_run(c, step, ctx):
    if ctx.get("stage") != "end":
        return None
    end = ctx["end"]
    line = end.check_acceptance()
    return None if line is None else Result(line, False)


def _fix_tickets(c, step, ctx):
    source, stage = step["inputs"].get("source"), ctx.get("stage")
    if (stage, source) == ("accept-fail", "acceptance"):
        return Result(ctx["end"].fix_acceptance(), False)
    if (stage, source) == ("review-fail", "feature-review"):
        from skywrights.conductor.phases.final import Final

        return Result(Final.fix_ticket(c, ctx["round"], ctx["findings"]).as_posix(), False)
    return None


def _review(c, step, ctx):
    if ctx.get("stage") != "end":
        return None
    from skywrights.conductor.phases.final import Final

    if c.deferred() or Final.round_tickets(c):
        return Result(Final.hand_out(c), False)
    return None


HANDLES = {("run", "tester"): _tester, ("run", "for_each_ticket"): _tickets, ("run", "gate"): _gate,
           ("run", "acceptance_run"): _acceptance_run, ("run", "fix_tickets"): _fix_tickets,
           ("run", "review"): _review}
