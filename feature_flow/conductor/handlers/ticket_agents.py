"""The ticket steps that hand a task to an agent: the scouts, the consults, the builder and the review.

`agent` hands out the build (`Build.hand_out`; the step only logs where it ran). `scout` is pulled by the session
after the BUILD or REVIEW line, so its step is read, not run: `scouts_on` says whether the document's scout step of
a phase is on (`enabled` false, or no such step in an approved flow, means off; true and "by-mode" follow the
mode's scout settings, which a true cannot override). `consult` hands its question out where the step stands, at
stage "review" (after the checks, before the review): the ASK line of `Ask.hand_out`, and once the answer is
recorded the walk goes on at the next step. The template's own `ticket-ask` (`REACTIVE`) is the builder's or
reviewer's `ASK:` reply, which needs no step to run. `review` hands out the REVIEW line (`Review.hand_out`).
`ctx["stage"]` is "build" (the BUILD line goes out) or "review" (the checks passed). Outside an approved
version 3 flow nothing here runs a step: the phases hand out as they always did.
"""

from feature_flow.conductor.handlers._result import Result
from feature_flow.infra.block_evidence import KEY

REACTIVE = "ticket-ask"
BUILDER = "ticket-builder"
ASKED = "agent_asked"


def _log(c, step):
    from feature_flow.conductor import interpreter

    if interpreter.program_for(c).approved:
        c.log("BLOCK-STEP %s" % step["id"])


def _agent(c, step, ctx):
    if ctx.get("stage") == "build" and step["inputs"].get("role") == BUILDER:
        _log(c, step)
    return None


def _scout(c, step, ctx):
    return None


def _consult(c, step, ctx):
    if ctx.get("stage") != "review" or step["id"] == REACTIVE:
        return None
    key = "%s:%s:%s" % (c.get("num"), step["id"], c.num("round"))
    asked = c.get(ASKED).split()
    if key in asked:
        return None
    from feature_flow.conductor.phases.ask import Ask

    c.st[ASKED] = " ".join(asked + [key])
    c.st["ask_step"] = step["id"]
    c.st["review_attempt"] = c.num("review_attempt") + 1  # the hand-out gives it back: this is no review attempt
    _log(c, step)
    role = step["inputs"]["role"]
    return Result(Ask.hand_out(c, "review", role[len("flow-"):] if role.startswith("flow-") else role,
                               step["inputs"]["question"]))


def _review(c, step, ctx):
    if ctx.get("stage") != "review":
        return None
    from feature_flow.conductor.phases.review import Review

    _log(c, step)
    return Result(Review.hand_out(c))


def at_build(ws):
    """The build step logs where the BUILD line goes out (an approved flow only)."""
    if KEY in ws.all:
        from feature_flow.conductor import interpreter

        interpreter.walk(ws, "ticket", {"stage": "build"})


def hand_review(ws):
    """The line after a passed build: the ASK of a consult step before the review, else the REVIEW line."""
    if KEY in ws.all:
        from feature_flow.conductor import interpreter

        result = interpreter.walk(ws, "ticket", {"stage": "review"})
        if result is not None:
            return result.line
    from feature_flow.conductor.phases.review import Review

    return Review.hand_out(ws)


def scouts_on(ws, phase):
    """True when the scouts of this phase (build, review) are on: the mode's scout settings, and in an approved flow
    also a scout step of that phase that is not switched off."""
    if not ws.scouts_on or KEY not in ws.all:
        return ws.scouts_on
    from feature_flow.conductor import interpreter

    found = [s for s in interpreter.program_for(ws).ticket_steps
             if s["type"] == "scout" and s["inputs"].get("phase") == phase]
    return any(s["inputs"].get("enabled") is not False for s in found)


HANDLES = {("ticket", "agent"): _agent, ("ticket", "scout"): _scout, ("ticket", "consult"): _consult,
           ("ticket", "review"): _review}
