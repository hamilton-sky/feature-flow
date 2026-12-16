"""The facts a Block Flow `when` reads at a boundary, measured by the conductor from git and its own records.

A fact the boundary does not have is left out of the dict, so a condition on it is false and named (see
feature_flow/plan/block_conditions.py). Ticket facts exist at the four ticket boundaries, `touches`, `check` and
`diff_lines` only where the ticket has a build to look at, and only `mode`, `diff_lines` and `budget_spent` after
the tickets."""

import re

from feature_flow.conductor import budget
from feature_flow.conductor.revisions import changed_files
from feature_flow.infra import git

# the failure source a build check reports (conductor/buildchecks.py), by the id a `check` condition names
_BUILT_IN = {"floor guard": "floor-guard", "footprint check": "footprint", "test first": "test-first",
             "done when": "done-when", "acceptance tests": "ticket-acceptance"}
_GATED = ("test-first", "done-when", "ticket-acceptance")
_FIELD = re.compile(r"^([A-Za-z][A-Za-z0-9_-]*):[ \t]*(.*)$")


def _fields(text):
    """The header lines of a ticket (`Level: 3`), before its first `## ` section."""
    found = {}
    for line in text.split("\n## ", 1)[0].splitlines():
        match = _FIELD.match(line)
        if match:
            found.setdefault(match.group(1), match.group(2).strip())
    return found


def _percent(c):
    minutes = c.num_all("budget")
    return budget.spent_minutes(c) * 100 // minutes if minutes else None


def _results(ws, data, boundary, source):
    """The last result of each check for this ticket: its appended checks, and the build checks that ran."""
    found = {}
    for row in data["checks"]:
        if row.get("ticket") == ws.get("num") and row["attempts"]:
            found[row.get("step", row["id"])] = row["attempts"][-1]["status"]
    for ident in ("floor-guard", "footprint") + (_GATED if ws.gate_on else ()):
        found[ident] = "passed"
    if boundary == "on_fail" and _BUILT_IN.get(source):
        found[_BUILT_IN[source]] = "failed"
    return found


def _chosen(data, ticket, kinds):
    return {row["step"]: row["selected"] for row in data["routes"]
            if row["ticket"] == ticket and row["kind"] in kinds}


def measure(ws, boundary, data, source=""):
    """The facts at boundary for ws's ticket (the feature, after the tickets). `source` is what failed at on_fail:
    the name of the build check, or of the review, that sent the ticket back."""
    c = ws.c
    facts = {"mode": data["mode"], "budget_spent": _percent(c)}
    plan = c.plan.as_posix()
    if boundary == "after_tickets":
        facts["diff_lines"] = git.diff_size(data["initial_revision"], "HEAD", plan, cwd=c.folder)[1]
        return facts
    num = ws.get("num")
    facts.update(
        level=ws.num("level"), ticket=_fields(ws.ticket_at_base()),
        # the current failure counts at on_fail: the ticket is sent back right after, and `round` counts it then
        failures=ws.num("round") + (1 if boundary == "on_fail" else 0),
        attempt=ws.num("attempt") + (1 if boundary == "before_build" else 0),
        decisions=_chosen(data, num, ("decide", "ask_human")), reviews={}, consults={})
    if boundary != "before_build":
        facts["touches"] = changed_files(ws, ws.get("base"))
        facts["diff_lines"] = git.diff_size(ws.get("base"), "HEAD", plan, cwd=ws.folder)[1]
        facts["checks"] = _results(ws, data, boundary, source)
    return facts
