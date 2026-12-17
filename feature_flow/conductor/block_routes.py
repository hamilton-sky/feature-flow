"""Run the approved `when` steps of a version 2 Block Flow at a boundary and record each route they take.

The hooks in the phases call `at`, `on_fail` and `after_tickets`. Each does nothing, and writes nothing, unless the
run has an active version 2 flow. A route reaches a `run_check`, another `when`, a review or a consult (the
targets of block_targets, which hand the ticket to a later phase and `resume` the route when it comes back), a
`decide` or `ask_human` (block_decide, which pauses the ticket for a pick and parks the rest of the route), or one
of the route words `build` and `stop`."""

from pathlib import Path

from feature_flow.conductor import block_decide, block_facts, block_runtime, block_targets
from feature_flow.conductor.errors import Stop
from feature_flow.plan import block_conditions

_STEPS = 32  # a route that evaluates more `when` steps than this loops
_END = object()  # the boundary is over and the phase carries on
_ROOT = "@root"  # a queued item that evaluates a step hung at the boundary


class _Walk:
    def __init__(self, ws, boundary, source=""):
        self.ws, self.c, self.boundary = ws, ws.c, boundary
        self.data = block_runtime.active(self.c)
        self.approved = block_runtime._pinned(self.c, self.data)
        self.facts = block_facts.measure(ws, boundary, self.data, source)
        self.ticket = None if boundary == "after_tickets" else ws.get("num")
        self.at = (ws.num("round"), ws.num("attempt"))
        self.notes = []
        self.evaluated = 0
        self.resumed = False  # the route was parked and is run again: the ticket's phase is not mid-judgement

    def roots(self):
        return self.run([(step["id"], _ROOT) for step in self.approved.boundaries[self.boundary]])

    def run(self, queue):
        """Run the queued (step id, target) items in order, each `when` putting its targets in front. A target
        that hands the ticket to a later phase returns its line, with the rest of the queue kept."""
        while queue:
            owner, name = queue.pop(0)
            step = self.approved.routed.get(owner) or next(
                item for item in self.approved.boundaries[self.boundary] if item["id"] == owner)
            out = self.root(step, queue) if name == _ROOT else self.target(step, name, queue)
            if out is not None:
                return None if out is _END else out
        return None

    def root(self, step, queue):
        kind = step["type"]
        if kind == "when":
            return self.when(step, queue)
        if kind == "run_check":
            if self.ticket is not None and "ticket" in step["inputs"] and step["inputs"]["ticket"] != self.ticket:
                return None
            return self.check(step)
        if kind in ("decide", "ask_human"):
            return self.decision(step, queue)
        raise self.unsupported(step["id"])

    def unsupported(self, ident):
        return Stop("Block Flow target %s is not supported yet" % ident)

    # ---- a when ---------------------------------------------------------

    def recorded(self, step):
        return next((row for row in self.data["routes"]
                     if (row["step"], row["boundary"], row["ticket"], row.get("round"), row.get("attempt"))
                     == (step["id"], self.boundary, self.ticket) + self.at), None)

    def when(self, step, queue):
        self.evaluated += 1
        if self.evaluated > _STEPS:
            raise Stop("Block Flow step %s routes through more than %d steps: it loops" % (step["id"], _STEPS))
        inputs = step["inputs"]
        row = self.recorded(step)  # a boundary met again for the same attempt keeps its first route
        if row is None:
            read = []
            held = block_conditions.evaluate(inputs["condition"], self.facts, read)
            selected = "then" if held else ("otherwise" if "otherwise" in inputs else "none")
            row = self.record(step, selected, "; ".join(read) or "no fact read")
        if row["selected"] != "none":
            queue[0:0] = [(step["id"], name) for name in inputs.get(row["selected"], ())]
        return None

    def decision(self, step, queue):
        """A decide or ask_human: it carries on with its targets queued, or the ticket waits for a pick. The line of
        what it waits for ends the boundary; on_fail has no caller to take it, so the build that follows hands it out."""
        line = block_decide.reach(self, step, queue)
        if line is None:
            return None
        return _END if self.boundary == "on_fail" else self.ws.emit(line)

    def record(self, step, selected, reason):
        data, ws = self.data, self.ws
        row = {"sequence": block_runtime._sequence(data), "step": step["id"], "boundary": self.boundary,
               "ticket": self.ticket, "kind": "when", "selected": selected, "by": "script", "reason": reason,
               "plan_revision": data["plan_revision"], "round": self.at[0], "attempt": self.at[1]}
        data["routes"].append(row)
        block_runtime._save(self.c, data)
        ws.log("BLOCK-ROUTE %s %s script" % (step["id"], selected))
        return row

    # ---- the targets ----------------------------------------------------

    def target(self, step, name, queue):
        if name == "stop":
            who = self.c.feature if self.ticket is None else self.ws.ticket_name()
            stop = "%s stopped by Block Flow step %s: %s" % (who, step["id"], step["reason"])
            self.c.all["block_stop"] = stop  # every later next prints it
            self.c.save()
            raise Stop(stop)
        if name == "build":
            return self.rework(step)
        found = self.approved.routed.get(name)
        if found is None:
            raise self.unsupported(name)
        kind = found["type"]
        if kind == "when":
            return self.when(found, queue)
        if kind == "run_check":
            return self.check(found)
        if kind == "review" and found["inputs"].get("scope") == "ticket":
            return block_targets.review(self, found, queue)
        if kind == "agent":
            return block_targets.consult(self, found, queue)
        if kind in ("decide", "ask_human"):
            return self.decision(found, queue)
        raise self.unsupported(name)

    def rework(self, step):
        """`build`: before a build, and while a failure sends the ticket back anyway, it carries on."""
        if self.boundary in ("before_build", "on_fail"):
            return _END
        if self.ticket is None:
            raise Stop("Block Flow step %s routes to build after the tickets, when no ticket is left to build"
                       % step["id"])
        kind = "check" if self.boundary == "after_build" else "review"
        return self.ws.send_back("Block Flow step %s" % step["id"], step["reason"], kind=kind)

    def check(self, step):
        """Run a registered check for this ticket (or the feature). A failure sends the ticket back with its
        output where a build can still follow, joins the findings of a failure on its way back, and stops the
        run elsewhere."""
        folder = Path(self.ws.folder or self.c.top).resolve()
        row, output = block_runtime.routed_check(self.c, self.data, self.approved, step, self.ticket, folder, self.boundary)
        if output is None:
            return None
        if self.boundary == "on_fail":
            self.notes.append("Block Flow check %s failed:\n%s" % (step["id"], output))
            return None
        if self.boundary in ("after_build", "after_review"):
            kind = "check" if self.boundary == "after_build" else "review"
            return self.ws.send_back("Block Flow check %s" % step["id"], output, kind=kind)
        raise Stop(block_runtime._failure(row))


def _open(ws, boundary, source=""):
    data = block_runtime.active(ws.c)
    if data is None or data["version"] != 2 or block_runtime._pinned(ws.c, data).version == 3:
        return None  # a version 3 flow has no boundaries: the interpreter walks it
    return _Walk(ws, boundary, source)


def at(ws, boundary):
    """Run the boundary's steps: None to carry on, or the line of the build a route sent the ticket back to."""
    walk = _open(ws, boundary)
    if walk is None:
        return None
    if boundary != "before_build":
        return walk.roots()
    block_decide.hold(ws)  # a decision an on_fail route asked for comes before the build
    line = walk.roots()
    if line:  # the build's caller cannot take a line back
        raise block_decide.Handout(line)
    return None


def on_fail(ws, source, report):
    """Run the on_fail steps for a ticket about to be sent back by `source`: the report, with the output of any
    check a route ran added."""
    walk = _open(ws, "on_fail", source)
    if walk is None:
        return report
    walk.roots()
    return "\n\n".join([report] + walk.notes)


def resume(ws):
    """The targets a review or a consult left in a route: run them now that it is back. The line of what they
    hand out, or None to carry on."""
    boundary, items = block_targets.take_parked(ws)
    walk = _open(ws, boundary) if boundary else None
    if walk is None:
        return None
    walk.resumed = True
    return walk.run(items)
