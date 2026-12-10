"""Run the approved `when` steps of a version 2 Block Flow at a boundary and record each route they take.

The hooks in the phases call `at`, `on_fail` and `after_tickets`. Each does nothing, and writes nothing, unless the
run has an active version 2 flow. A route reaches a `run_check`, another `when`, or one of the route words `build`
and `stop`; a review, a consult, `decide` and `ask_human` are the next tickets' work and stop the run for now."""

from pathlib import Path

from feature_flow.conductor import block_facts, block_runtime
from feature_flow.conductor.errors import Stop
from feature_flow.plan import block_conditions

_DEPTH = 32  # a route that leads through more steps than this loops
_END = object()  # the boundary is over and the phase carries on


class _Walk:
    def __init__(self, ws, boundary, source=""):
        self.ws, self.c, self.boundary = ws, ws.c, boundary
        self.data = block_runtime.active(self.c)
        self.approved = block_runtime._pinned(self.c, self.data)
        self.facts = block_facts.measure(ws, boundary, self.data, source)
        self.ticket = None if boundary == "after_tickets" else ws.get("num")
        self.at = (ws.num("round"), ws.num("attempt"))
        self.notes = []

    def roots(self):
        for step in self.approved.boundaries[self.boundary]:
            out = self.root(step)
            if out is not None:
                return None if out is _END else out
        return None

    def root(self, step):
        kind = step["type"]
        if kind == "when":
            return self.when(step, 0)
        if kind == "run_check":
            if self.ticket is not None and step["inputs"].get("ticket") != self.ticket:
                return None
            return self.check(step)
        raise self.unsupported(step["id"])

    def unsupported(self, ident):
        return Stop("Block Flow target %s is not supported yet" % ident)

    # ---- a when ---------------------------------------------------------

    def recorded(self, step):
        return next((row for row in self.data["routes"]
                     if (row["step"], row["boundary"], row["ticket"], row.get("round"), row.get("attempt"))
                     == (step["id"], self.boundary, self.ticket) + self.at), None)

    def when(self, step, depth):
        if depth > _DEPTH:
            raise Stop("Block Flow step %s routes through more than %d steps: it loops" % (step["id"], _DEPTH))
        inputs = step["inputs"]
        row = self.recorded(step)  # a boundary met again for the same attempt keeps its first route
        if row is None:
            read = []
            held = block_conditions.evaluate(inputs["condition"], self.facts, read)
            selected = "then" if held else ("otherwise" if "otherwise" in inputs else "none")
            row = self.record(step, selected, "; ".join(read) or "no fact read")
        for target in inputs.get(row["selected"], ()) if row["selected"] != "none" else ():
            out = self.target(step, target, depth)
            if out is not None:
                return out
        return None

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

    def target(self, step, name, depth):
        if name == "stop":
            who = self.c.feature if self.ticket is None else self.ws.ticket_name()
            raise Stop("%s stopped by Block Flow step %s: %s" % (who, step["id"], step["reason"]))
        if name == "build":
            return self.rework(step)
        found = self.approved.routed.get(name)
        if found is None:
            raise self.unsupported(name)
        if found["type"] == "when":
            return self.when(found, depth + 1)
        if found["type"] == "run_check":
            return self.check(found)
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
        row, output = block_runtime.routed_check(self.c, self.data, self.approved, step, self.ticket, folder)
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
    return _Walk(ws, boundary, source) if data is not None and data["version"] == 2 else None


def at(ws, boundary):
    """Run the boundary's steps: None to carry on, or the line of the build a route sent the ticket back to."""
    walk = _open(ws, boundary)
    return walk.roots() if walk else None


def on_fail(ws, source, report):
    """Run the on_fail steps for a ticket about to be sent back by `source`: the report, with the output of any
    check a route ran added."""
    walk = _open(ws, "on_fail", source)
    if walk is None:
        return report
    walk.roots()
    return "\n\n".join([report] + walk.notes)
