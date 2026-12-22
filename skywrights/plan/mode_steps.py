"""The five built-in modes written out fully as step documents.

Built from the version 1 projection of plan/mode_template.py: every step of `mode_flow(mode)` keeps its id, type and inputs,
the pre-plan, run-level and ticket steps of the interpreter are added around them.
"""

from copy import deepcopy

from skywrights.plan.mode_template import mode_flow

_FEATURE_REVIEW = ("small", "feature", "careful")


def _new(name, kind, inputs, reason, *needs):
    step = {"id": name, "type": kind, "version": 3, "inputs": inputs, "reason": reason}
    if needs:
        step["needs"] = list(needs)
    return step


def _scout(name, phase, reason, *needs):
    return _new(name, "scout", {"phase": phase, "limit": 2, "enabled": "by-mode"}, reason, *needs)


def _add_need(step, name):
    step["needs"] = [*(need for need in step.get("needs", []) if need != name), name]


def _pre_plan(mode, by_id, steps):
    """Return the steps of the plan phase with the brainstorm and the plan scouts added."""
    if mode == "explore":
        old = by_id["explore"]
        brainstorm = _new("explore", "brainstorm", {"type": "explore"}, old["reason"], *old.get("needs", []))
        return [brainstorm if step["id"] == "explore" else step for step in steps]
    if mode == "fix":
        return steps
    before = []
    if mode in ("feature", "careful"):
        before.append(_new(
            "brainstorm", "brainstorm", {"type": "by-user", "offer": mode == "feature"},
            "Ask the brainstorm questions before the plan is written. "
            + ("Required in careful mode." if mode == "careful" else
               "Offered to the user for an idea that is still fuzzy.")))
    before.append(_scout("plan-scouts", "plan",
                         "Cheap read-only helpers look at the code before the plan is written when the mode "
                         "enables scouts.", *(step["id"] for step in before)))
    _add_need(by_id["plan"], "plan-scouts")
    position = next(i for i, step in enumerate(steps) if step["id"] == "plan")
    return [*steps[:position], *before, *steps[position:]]


def _ticket_steps(mode, by_id, loop):
    """Add the ticket scouts and the ticket ask to the loop's steps and wire them in."""
    scouts = _scout("build-scouts", "build",
                    "Code and web scouts help the first attempt of a ticket when the mode enables them. "
                    + ("Small mode has them off by default." if mode == "small" else
                       "The mode's settings decide."), "smoke")
    ask = _new("ticket-ask", "consult", {
        "role": "architect", "from": "agent",
        "question": "Does the change hold a design choice the ticket does not settle?",
    }, "When the builder raised a question, ask one read-only role and hand the answer to the review.",
        "test-first")
    review = _scout("review-scouts", "review",
                    "Cheap helpers read the change before the reviewer when the mode enables scouts.", "ticket-ask")
    _add_need(by_id["build"], "build-scouts")
    for first in ("ticket-review", "boundary"):
        if first in by_id:
            by_id[first]["needs"] = ["review-scouts"]
    names = loop["inputs"]["steps"]
    names.insert(names.index("build"), "build-scouts")
    names.insert(names.index("test-first") + 1, "ticket-ask")
    names.insert(names.index("ticket-ask") + 1, "review-scouts")
    return {"build-scouts": scouts, "ticket-ask": ask, "review-scouts": review}


def _run_level(mode, by_id):
    """The tester, the end-of-run steps, the plan repair and the handoff, in declaration order."""
    tester = _new("tester", "tester", {},
                  "Have the tester write the acceptance tests from the spec before the first ticket.",
                  *(("base-gate",) if "base-gate" in by_id else ()))
    _add_need(by_id["tickets"], "tester")
    last = next((name for name in ("remainder-checkpoint", "checkpoint") if name in by_id
                 and by_id[name]["inputs"].get("cadence") == "end"), "tickets")
    acceptance = _new("acceptance-run", "acceptance_run", {"on_fail": "acceptance-fixes"},
                      "Run the approved acceptance command once every ticket is resolved.", last)
    fixes = _new("acceptance-fixes", "fix_tickets", {"source": "acceptance", "max_rounds": 2},
                 "A failed acceptance run opens bounded fix tickets and builds them.", "acceptance-run")
    tail = "acceptance-fixes"
    after = []
    if mode in _FEATURE_REVIEW:
        _add_need(by_id["feature-review"], "acceptance-fixes")
        # A version 3 flow is checked without template ids, so a review may only fail to build or stop.
        by_id["feature-review"]["inputs"]["on_fail"] = "build"
        after.append(_new("feature-review-fixes", "fix_tickets", {"source": "feature-review", "max_rounds": 2},
                          "A failed feature review opens bounded fix tickets and builds them.", "feature-review"))
        tail = "feature-review-fixes"
    repair = _new("plan-repair", "plan_repair", {"on": "stuck"},
                  "A stuck ticket repairs the plan once, then is built again from the repaired plan.")
    handoff = _new("handoff", "handoff", {"after_tickets": "by-mode"},
                   "Hand off after the mode's default number of tickets so a fresh session continues.", tail)
    return tester, [acceptance, fixes], after, [repair, handoff]


def mode_flow_v3(mode):
    """Return a fresh version 3 document of the selected built-in mode."""
    flow = deepcopy(mode_flow(mode))
    steps = flow["steps"]
    by_id = {step["id"]: step for step in steps}
    steps = _pre_plan(mode, by_id, steps)
    flow["version"] = 3
    if mode == "explore":
        flow["steps"] = steps
        return flow

    loop = by_id["tickets"]
    extra = _ticket_steps(mode, by_id, loop)
    tester, end_run, review_fixes, closing = _run_level(mode, by_id)
    run_level = [step["id"] for step in (tester, *end_run, *review_fixes, *closing)]
    by_id["build-approved"]["inputs"]["then"].extend(run_level)

    ordered = []
    for step in steps:
        if step["id"] == "tickets":
            ordered.append(tester)
        ordered.append(step)
    flow["steps"] = _arrange(ordered, end_run, review_fixes, closing, extra)
    return flow


def _arrange(steps, end_run, review_fixes, closing, extra):
    """Place the end-of-run steps after the checkpoints, the ticket steps beside their neighbours."""
    result = []
    for step in steps:
        if step["id"] == "feature-review":
            result.extend(end_run)
            result.append(step)
            result.extend(review_fixes)
            result.extend(closing)
            continue
        if step["id"] == "build":
            result.append(extra["build-scouts"])
        result.append(step)
        if step["id"] == "test-first":
            result.extend([extra["ticket-ask"], extra["review-scouts"]])
    if not any(step["id"] == "acceptance-run" for step in result):
        position = next(i for i, step in enumerate(result) if step["id"] == "smoke")
        result[position:position] = [*end_run, *closing]
    return result
