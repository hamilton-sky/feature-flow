"""The rules of a version 3 flow that the schema cannot say: where the new blocks may stand."""

import re

from feature_flow.plan import block_context

_TICKET = re.compile(r"^[0-9]{2}$")


def _issue(index, message):
    return {"path": "$.steps[%d]" % index, "code": "graph", "message": message}


def _ancestors(steps):
    """{id: every id it needs, directly or through other steps} for steps whose needs are known."""
    by_id = {step["id"]: step for step in steps}
    found = {}

    def walk(name, seen):
        if name not in found:
            found[name] = set()
            for need in by_id.get(name, {}).get("needs", []):
                if need in by_id and need not in seen:
                    found[name] |= {need} | walk(need, seen | {name})
        return found[name]

    for name in by_id:
        walk(name, frozenset())
    return found


def check(flow):
    """Issues (code graph, the step's path) for a schema- and graph-valid version 3 flow."""
    steps = flow["steps"]
    issues = []
    by_type = {}
    for index, step in enumerate(steps):
        by_type.setdefault(step["type"], []).append(index)
    loops = by_type.get("for_each_ticket", [])
    if flow["flow"] != "explore" and not loops:
        issues.append({"path": "$.steps", "code": "graph",
                       "message": "A build mode needs a tickets step (type for_each_ticket)."})
    for kind in ("for_each_ticket", "tester", "acceptance_run"):
        for index in by_type.get(kind, [])[1:]:
            issues.append(_issue(index, "At most one %s step is allowed." % kind))

    ancestors = _ancestors(steps)
    ids = {step["id"]: step for step in steps}
    loop_ids = {steps[i]["id"] for i in loops}
    for index in by_type.get("tester", []):
        after = steps[index]["inputs"].get("after_ticket")
        if after is not None and not _TICKET.match(str(after)):
            issues.append(_issue(index, "after_ticket must be a two digit ticket number."))
    for index in by_type.get("acceptance_run", []):
        step = steps[index]
        if not ancestors[step["id"]] & loop_ids:
            issues.append(_issue(index, "The acceptance_run step %s needs the tickets step." % step["id"]))
        target = ids.get(step["inputs"]["on_fail"])
        if target is None or target["type"] != "fix_tickets":
            issues.append(_issue(index, "on_fail of an acceptance_run must name a fix_tickets step."))
    for index in by_type.get("fix_tickets", []):
        step = steps[index]
        source = step["inputs"]["source"]
        reaches = [ids[name] for name in ancestors[step["id"]]]
        if source == "acceptance":
            found = any(other["type"] == "acceptance_run" for other in reaches)
        else:
            found = any(other["type"] == "review" and other["inputs"].get("scope") == "feature" for other in reaches)
        if not found:
            issues.append(_issue(index, "A fix_tickets step needs its source step (%s) in its needs." % (
                "an acceptance_run" if source == "acceptance" else "the feature review")))
    for index, step in enumerate(steps):
        if block_context.context_of(step) is None:
            continue
        inputs = step["inputs"]
        if step["type"] == "agent" and inputs.get("role") != "ticket-builder":
            issues.append(_issue(index, "The step %s has a context but its role is not ticket-builder: "
                                        "only the builder takes one." % step["id"]))
        if step["type"] == "scout" and inputs.get("phase") == "plan":
            issues.append(_issue(index, "The step %s is a plan scout: no approved flow exists yet "
                                        "when it runs, so it takes no context." % step["id"]))
    return issues
