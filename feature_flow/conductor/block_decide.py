"""The `decide` and `ask_human` steps of a version 2 Block Flow: a route that reaches one pauses the ticket for a pick.

A `decide` is answered by a fresh read-only role (`next` prints `DECIDE <role> <ticket> <step>`), an `ask_human` by
the user (`ASK-HUMAN <ticket> <step>`); both with the lane word. The decision waits in the evidence's `pending`, the
rest of its route is parked with the ticket (block_targets), and `next` prints the same line until `decide <step>
<file>` records a pick. The pick's option `then` targets run on the next `next`. An `ask_human` of an unattended run
takes its default, and so does a step that has already asked its `max` times (`by` `default` or `limit`).

A decision reached while a build is being handed out, or before it (the before_build and on_fail boundaries), cannot
return its line to the phase that asked, so `Handout` carries it to the command line instead."""

import json
from pathlib import Path

from feature_flow.conductor import block_facts, block_runtime, block_targets, contract
from feature_flow.conductor.errors import Stop

ASK, RESUME = "block_ask", "block_resume"  # the waiting decision of a ticket; the lanes whose picked route still runs
_UNASKED = ("default", "limit")  # the `by` of a route taken without asking
_READ_LIMIT = 1 << 20
_REASON_LIMIT = 500


class Handout(Exception):
    """The line `next` prints, with exit 0, raised where the phase that wanted a line cannot return it."""


def _line(ws, entry):
    if entry["kind"] == "decide":
        return "DECIDE %s %s %s%s" % (entry["by"], ws.ticket(), entry["step"], ws.lane_word())
    return "ASK-HUMAN %s %s%s" % (ws.ticket(), entry["step"], ws.lane_word())


def _targets(step, option):
    found = next(item for item in step["inputs"]["options"] if item["id"] == option)
    return [(step["id"], name) for name in found.get("then", ())]


def _record(ws, data, step, boundary, at, selected, by, reason):
    row = {"sequence": block_runtime._sequence(data), "step": step["id"], "boundary": boundary,
           "ticket": ws.get("num"), "kind": step["type"], "selected": selected, "by": by, "reason": reason,
           "plan_revision": data["plan_revision"], "round": at[0], "attempt": at[1]}
    data["routes"].append(row)
    ws.log("BLOCK-ROUTE %s %s %s" % (step["id"], selected, by))
    return row


# ---- reaching a decision --------------------------------------------------

def reach(walk, step, queue):
    """A `decide` or `ask_human` the walk met. None to carry on: its pick is already recorded, or its default was
    taken and the option's targets are in front of `queue`. Else the line of the decision it now waits for."""
    ws, data, inputs = walk.ws, walk.data, step["inputs"]
    row = walk.recorded(step)
    if row is not None:  # a boundary met again for the same attempt: a pick's targets already ran
        if row["by"] in _UNASKED:
            queue[0:0] = _targets(step, row["selected"])
        return None
    asked = sum(1 for item in data["routes"]
                if item["step"] == step["id"] and item["ticket"] == walk.ticket and item["by"] not in _UNASKED)
    by, why = None, ""
    if asked >= inputs.get("max", 1):
        by, why = "limit", "asked %d time(s) for this ticket already: the default" % asked
    elif step["type"] == "ask_human" and data["auto"]:
        by, why = "default", "unattended: the default"
    if by:
        _record(ws, data, step, walk.boundary, walk.at, inputs["default"], by, why)
        block_runtime._save(walk.c, data)
        queue[0:0] = _targets(step, inputs["default"])
        return None
    entry = {"step": step["id"], "ticket": walk.ticket, "kind": step["type"],
             "by": inputs["by"] if step["type"] == "decide" else "user",
             "options": [item["id"] for item in inputs["options"]], "default": inputs["default"],
             "asked": asked + 1, "lane": ws.lane or None}
    data["pending"].append(entry)
    block_targets.park(ws, walk.boundary, queue)
    ws.st[ASK] = json.dumps({"boundary": walk.boundary, "round": walk.at[0], "attempt": walk.at[1],
                             "facts": walk.facts}, sort_keys=True, default=str)
    block_runtime._save(walk.c, data)
    return _line(ws, entry)


def _entry(ws, data):
    """The decision this ticket waits for, if its state still says so."""
    if not ws.get(ASK):
        return None
    return next((item for item in data["pending"]
                 if item["lane"] == (ws.lane or None) and item["ticket"] == ws.get("num")), None)


def hold(ws):
    """A build is about to be handed out: if an on_fail route asked for a decision, hand that out instead. The
    state the send back set up is kept, and the build is handed out when the pick has been followed."""
    data = block_runtime.active(ws.c)
    entry = _entry(ws, data)
    if entry is not None:
        ws.save()
        raise Handout(ws.emit(_line(ws, entry)))


# ---- next: what waits, and what a pick left to do ------------------------

def _enter(c, lane):
    return c.pending_phase("decide", str(lane) if lane else None)


def wait(c, data):
    """From `next`: follow the route of a pick, then print the decision that still waits (again), or stop for an
    invalid pick. A decision whose ticket no longer waits for it (a reset) is dropped."""
    if data["version"] != 2:
        return
    _follow(c)
    data = block_runtime.active(c)
    for entry in list(data["pending"]):
        with _enter(c, entry["lane"]) as ws:
            if _entry(ws, data) != entry:
                data["pending"].remove(entry)
                block_runtime._save(c, data)
                continue
            if entry.get("invalid"):
                raise Stop("%s got a pick outside its options; a person answers with decide %s <file>"
                           % (entry["step"], entry["step"]))
            raise Handout(ws.emit(_line(ws, entry)))


def _follow(c):
    """Run the targets of each picked decision, in the lane it was asked in. A target that hands something out
    ends it with that line; a route that only carries on goes back to what the boundary interrupted."""
    todo = json.loads(c.all.get(RESUME) or "[]")
    while todo:
        lane, boundary = todo.pop(0)
        line = None
        with _enter(c, lane) as ws:
            kept = ws.get(block_targets.TODO)
            c.all[RESUME] = json.dumps(todo) if todo else ""
            c.save()
            try:
                line = _carry_on(ws, boundary)
            except Stop:  # a route to stop stays: every later next stops again
                ws.st[block_targets.TODO] = kept
                c.all[RESUME] = json.dumps([[lane, boundary]] + todo)
                c.save()
                raise
        if line:
            raise Handout(line)


def _carry_on(ws, boundary):
    from feature_flow.conductor import block_routes

    line = block_routes.resume(ws)
    if line is not None:
        return line
    if boundary in ("before_build", "on_fail"):
        from feature_flow.conductor.phases.build import Build

        return Build.hand_out(ws)
    if boundary == "after_review":
        return ws.pass_ticket()
    return None  # after_build: the build is judged again, and its decision is already recorded


# ---- the decide command ---------------------------------------------------

def _facts_text(facts):
    return "\n".join("  %s: %s" % (key, json.dumps(facts[key], sort_keys=True, default=str)) for key in sorted(facts))


def _options_text(inputs):
    return "\n".join("- %s: %s" % (item["id"], item["label"]) for item in inputs["options"])


def _prompt(ws, step, entry):
    inputs = step["inputs"]
    asked = json.loads(ws.get(ASK))
    findings = ws.findings_file
    where = "%s (none yet)" % findings if not findings.exists() else str(findings)
    if entry["kind"] == "decide":
        return "\n".join([
            "You are the %s, a fresh read-only role. Pick the next move for a ticket of this run. Do not change "
            "any file." % entry["by"], "",
            "Question: %s" % inputs["question"], "Step: %s (%s)" % (step["id"], step["reason"]),
            "Ticket: %s" % ws.ticket(), "Options:", _options_text(inputs),
            "Default: %s (taken when this step has already asked its limit)" % inputs["default"],
            "Latest findings: %s" % where, "Facts the conductor measured:", _facts_text(asked["facts"]), "", "---",
            contract.block("decider"), "---",
            "Read the ticket and the findings, then pick one option. Reply with your reasoning. %s"
            % contract.ending("decider")])
    lines = ["The run asks you, the user, a question.", "", "Question: %s" % inputs["question"],
             "Why it is asked: %s" % step["reason"], "Ticket: %s" % ws.ticket(), "Options:", _options_text(inputs),
             "Default: %s (an unattended run takes it without asking)" % inputs["default"],
             "Latest findings: %s" % where]
    if inputs.get("card"):
        lines.append("Card: %s" % inputs["card"])
    return "\n".join(lines + ["", "Ask the user to pick one option and give a reason, then write their answer as one "
                                  "line into the reply file:", "DECIDE: <option id> <reason>"])


def _reply(path):
    try:
        with open(path, "rb") as handle:
            raw = handle.read(_READ_LIMIT + 1)
    except OSError as err:
        raise Stop("cannot read the reply %s: %s" % (path, err.strerror))
    if len(raw) > _READ_LIMIT:
        raise Stop("the reply %s is larger than %d bytes" % (path, _READ_LIMIT))
    got = contract.parse(raw.decode("utf-8", errors="replace"), "decider")
    if got.legacy is None and got.status != "blocked":
        raise Stop("the reply %s has no last line DECIDE: <option id> <reason>" % path)
    if got.problem:
        raise Stop("the reply %s cannot be read: %s" % (path, got.problem))
    found = got.legacy
    return found.groups[0], " ".join(found.groups[1].split())[:_REASON_LIMIT]


def decide(c, step_id, what, lane=None):
    """`decide <step> prompt|<file> [lane]`: the prompt of the waiting decision, or its pick recorded."""
    c.check_owner()
    data = block_runtime.active(c)
    found = [] if data is None or data["version"] != 2 else [
        item for item in data["pending"] if item["step"] == step_id and (lane is None or str(item["lane"]) == lane)]
    if not found:
        raise Stop("no Block Flow decision %s is pending" % step_id)
    if len(found) > 1:
        raise Stop("Block Flow decision %s waits in more than one lane: add the lane" % step_id)
    entry = found[0]
    approved = block_runtime._pinned(c, data)
    step = approved.routed.get(step_id) or next(
        item for steps in approved.boundaries.values() for item in steps if item["id"] == step_id)
    with _enter(c, entry["lane"]) as ws:
        if _entry(ws, data) != entry:
            raise Stop("no Block Flow decision %s is pending" % step_id)
        if what == "prompt":
            return _prompt(ws, step, entry)
        return _pick(c, ws, data, step, entry, what)


def _pick(c, ws, data, step, entry, path):
    pick, reason = _reply(path)
    if pick not in entry["options"]:
        entry["invalid"] = pick
        block_runtime._save(c, data)
        raise Stop("%s: the pick %s is not one of %s" % (step["id"], pick, ", ".join(entry["options"])))
    asked = json.loads(ws.get(ASK))
    _record(ws, data, step, asked["boundary"], (asked["round"], asked["attempt"]), pick, entry["by"],
            reason or "no reason given")
    data["pending"].remove(entry)
    boundary, items = block_targets.take_parked(ws)
    block_targets.park(ws, boundary, _targets(step, pick) + items)
    ws.st[ASK] = ""
    todo = json.loads(c.all.get(RESUME) or "[]")
    c.all[RESUME] = json.dumps(todo + [[ws.lane or None, boundary]])
    block_runtime._save(c, data)
    return "OK %s %s" % (step["id"], pick)
