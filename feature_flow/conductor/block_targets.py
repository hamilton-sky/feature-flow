"""The route targets that hand a ticket to a later phase: one more review of it, and a consult of a read-only role.

Both go through the phases that exist (`Review.hand_out` and `Ask.hand_out`), so `next` prints the usual REVIEW
and ASK lines. The targets a route still had to run are kept with the ticket's state (`block_todo`) and run when
the review passes or the answer is recorded (`block_routes.resume`). What each ended with is kept per ticket in
`block_done` (`"<ticket>:<step>"` to its outcome and round), for the `review` and `consult` facts."""

import json

from feature_flow.conductor.errors import Stop

TODO, EXTRA, CONSULT, DONE = "block_todo", "block_extra", "block_consult", "block_done"
_REVIEW_AT = ("after_review",)
_CONSULT_AT = ("after_build", "after_review")


def extra(ws):
    """The extra review this ticket is in, as `park_review` saved it, else None."""
    raw = ws.get(EXTRA)
    return json.loads(raw) if raw else None


def review_notes(ws):
    """The prompt note of an extra review: the step that sent the ticket and why."""
    found = extra(ws)
    if not found:
        return []
    return ["Block Flow step %s sends this ticket to one more review: %s" % (found["step"], found["reason"])]


def _marks(ws):
    return json.loads(ws.get(DONE) or "{}")


def _mark(ws, step, outcome):
    marks = _marks(ws)
    marks["%s:%s" % (ws.get("num"), step)] = {"outcome": outcome, "round": ws.num("round")}
    ws.st[DONE] = json.dumps(marks, sort_keys=True)
    ws.log("BLOCK-ROUTE %s %s script" % (step, outcome))


def park(ws, boundary, queue):
    """Keep the targets still to run with the ticket."""
    ws.st[TODO] = json.dumps({"boundary": boundary, "items": [list(item) for item in queue]})


def take_parked(ws):
    """The parked (boundary, items), forgotten; (None, []) when there are none."""
    raw = ws.get(TODO)
    ws.st[TODO] = ""
    if not raw:
        return None, []
    saved = json.loads(raw)
    return saved["boundary"], [tuple(item) for item in saved["items"]]


def _where(step, boundaries, what):
    return Stop("Block Flow step %s is %s, which runs at %s: hang the step that routes to it there"
                % (step["id"], what, " or ".join(boundaries)))


# ---- an extra review ------------------------------------------------------

def review(walk, step, queue):
    """Hand the ticket out for one more review, with the step's specialty."""
    ws, inputs = walk.ws, step["inputs"]
    if walk.boundary not in _REVIEW_AT:
        raise _where(step, _REVIEW_AT, "an extra review of the ticket")
    from feature_flow.conductor.phases.review import Review

    park(ws, walk.boundary, queue)
    ws.st[EXTRA] = json.dumps({"step": step["id"], "reason": step["reason"], "boundary": walk.boundary,
                               "specialty": inputs.get("specialty", ""), "rounds": inputs["rounds"],
                               "on_fail": inputs["on_fail"]})
    ws.st.update({"review_pass": "single", "review_attempt": 0})
    return Review.hand_out(ws)


def reviewed(ws, verdict, findings):
    """The verdict (pass or fail) of the extra review: the line that follows, or None when the ticket carries on
    (its route went on and nothing else was handed out)."""
    from feature_flow.conductor import block_routes
    from feature_flow.conductor.policy import limits

    found = extra(ws)
    step = found["step"]
    ws.st[EXTRA] = ""
    previous = _marks(ws).get("%s:%s" % (ws.get("num"), step), {})
    if verdict == "pass":
        _mark(ws, step, "pass")
        return block_routes.resume(ws)
    take_parked(ws)  # the ticket goes back to build: its route is evaluated again afterwards
    _mark(ws, step, "fail")
    marks = _marks(ws)
    key = "%s:%s" % (ws.get("num"), step)
    marks[key]["fails"] = previous.get("fails", 0) + 1
    ws.st[DONE] = json.dumps(marks, sort_keys=True)
    cap = limits.round_cap(ws.num("level"), ws.max_rounds) if found["rounds"] == "by-level" else found["rounds"]
    source = "Block Flow review %s" % step
    if found["on_fail"] == "stop":
        raise Stop("%s stopped by Block Flow step %s: %s" % (ws.ticket_name(), step, found["reason"]))
    if found["on_fail"] != "build":
        raise Stop("Block Flow review %s has on_fail %r: a routed review's on_fail is build or stop"
                   % (step, found["on_fail"]))
    if marks[key]["fails"] > cap:
        raise Stop("%s still fails the %s after %d round(s)" % (ws.ticket_name(), source, cap))
    return ws.send_back(source, block_routes.on_fail(ws, source, findings))


# ---- a consult ------------------------------------------------------------

def consult(walk, step, queue):
    """Hand the step's question to its role as an ASK; None when this round's answer is already recorded."""
    ws = walk.ws
    after_send_back = walk.boundary == "on_fail" and walk.resumed  # the ticket is already sent back
    if walk.boundary not in _CONSULT_AT and not after_send_back:
        raise _where(step, _CONSULT_AT, "a consult")
    held = _marks(ws).get("%s:%s" % (ws.get("num"), step["id"]))
    if held and held["round"] == ws.num("round"):
        return None
    from feature_flow.conductor.phases.ask import Ask

    role = step["inputs"]["role"]
    park(ws, walk.boundary, queue)
    ws.st[CONSULT] = step["id"]
    if after_send_back:  # the hand-out gives back the attempt the sent-back ticket has not made yet
        ws.st["attempt"] = ws.num("attempt") + 1
    return Ask.hand_out(ws, "block", role[len("flow-"):] if role.startswith("flow-") else role, step["reason"])


def abandon(ws):
    """The consult went to the user without an ASK: forget the parked route and the consult it waited for."""
    take_parked(ws)
    ws.st[CONSULT] = ""


def answered(ws, verdict):
    """The consult's answer is in: keep its outcome (given or user) for the `consult` fact. An answer for the
    user ends the route: the ticket is built again with the user's answer."""
    step = ws.get(CONSULT)
    if not step:
        return
    ws.st[CONSULT] = ""
    _mark(ws, step, verdict)
    if verdict == "user":
        take_parked(ws)
