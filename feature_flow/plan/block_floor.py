"""The floor layer: a version 2 or 3 flow that builds keeps the floor on every path to done. Pure: reads only its argument."""

from feature_flow.plan.block_modes import mode_flow
from feature_flow.plan.block_modes_v3 import mode_flow_v3
from feature_flow.plan.block_ratchet import READ_ONLY_ROLES, before, classify

_STOP = "stop"
_ROUTE_WORDS = ("build", _STOP)
_TICKET_CHECKS = ("floor-guard", "footprint", "test-first")
_ASK = ("decide", "ask_human")


class _Stops:
    """The must-set of a path that ends without reaching done: it is exempt from every floor item."""


STOPS = _Stops()


def _meet(left, right):
    """The items kept on both of two paths; a stopped path keeps nothing to check."""
    if left is STOPS:
        return right
    if right is STOPS:
        return left
    return left & right


def _groups(step):
    """(child ids, whether they are route targets) for each group of children a step owns."""
    inputs = step.get("inputs") or {}
    kind = step.get("type")
    if kind == "when":
        return [(inputs.get(group) or [], True) for group in ("then", "otherwise")]
    if kind in _ASK:
        return [([name for option in inputs.get("options") or [] for name in option.get("then") or []], True)]
    if isinstance(inputs.get("steps"), list):
        return [(inputs["steps"], False)]
    return []


def _owned(steps):
    return {name for step in steps for ids, _ in _groups(step) for name in ids}


class _Walk:
    """Walk what runs, taking each `when` both ways and each option of each decision."""

    def __init__(self, steps, template_ids):
        self.by_id = {step["id"]: step for step in steps}
        self.template_ids = template_ids
        self.active = []

    def sequence(self, ids, routes):
        must, may = frozenset(), set()
        for name in ids:
            if routes and name == _STOP:
                return STOPS, may
            if routes and name in _ROUTE_WORDS or name not in self.by_id:
                continue
            kept, seen = self.node(name)
            may |= seen
            if kept is STOPS:
                return STOPS, may
            must |= kept
        return must, may

    def node(self, name):
        if name in self.active:
            return frozenset(), set()
        step = self.by_id[name]
        self.active.append(name)
        try:
            inputs = step.get("inputs") or {}
            kind = step.get("type")
            branches = []
            if kind == "when":
                branches.append(self.sequence(inputs.get("then") or [], True))
                if inputs.get("otherwise") is not None:
                    branches.append(self.sequence(inputs["otherwise"], True))
                elif name in self.template_ids and "decision" in (inputs.get("condition") or {}):
                    # An unapproved plan never builds: the template's entry is not a path to done.
                    branches.append((STOPS, set()))
                else:
                    branches.append((frozenset(), set()))
            elif kind in _ASK:
                for option in inputs.get("options") or []:
                    branches.append(self.sequence(option.get("then") or [], True))
            elif kind != "for_each_ticket":
                for ids, routes in _groups(step):
                    branches.append(self.sequence(ids, routes))
            must = STOPS if branches else frozenset()
            may = set()
            for kept, seen in branches:
                must = _meet(must, kept)
                may |= seen
            return (STOPS if must is STOPS else must | {name}), may | {name}
        finally:
            self.active.pop()


def _ancestors(steps):
    needs = {step["id"]: step.get("needs") or [] for step in steps}
    found = {}

    def climb(name, path):
        if name in found:
            return found[name]
        found[name] = set()
        for other in needs.get(name, []):
            if other in needs and other not in path:
                found[name] |= {other} | climb(other, path | {name})
        return found[name]

    for name in needs:
        climb(name, frozenset())
    return found


def _issue(paths, name, message):
    return {"path": paths.get(name, "$.steps"), "code": "floor", "message": "floor: " + message}


def _asks(steps, paths, template_ids):
    issues = []
    for step in steps:
        kind, name, inputs = step["type"], step["id"], step.get("inputs") or {}
        if kind not in _ASK:
            continue
        options = inputs.get("options") or []
        by_id = {option.get("id"): option for option in options}
        if name not in template_ids:
            if "default" not in inputs:
                issues.append(_issue(paths, name, "%s %s has no default option." % (kind, name)))
            elif inputs["default"] not in by_id:
                issues.append(_issue(paths, name, "%s %s default %s is not one of its options." % (
                    kind, name, inputs["default"])))
        if kind == "decide" and inputs.get("by") not in READ_ONLY_ROLES:
            issues.append(_issue(paths, name, "decide %s is by %s, which is not a read-only role." % (
                name, inputs.get("by"))))
        routing = [option.get("id") for option in options if "build" in (option.get("then") or [])]
        if routing and not isinstance(inputs.get("max"), int):
            issues.append(_issue(paths, name, "%s %s routes option %s to build and needs max." % (
                kind, name, routing[0])))
        default = by_id.get(inputs.get("default"))
        if default is not None and "build" in (default.get("then") or []):
            issues.append(_issue(paths, name, "%s %s default option %s routes to build, so the cycle is not bounded." % (
                kind, name, inputs["default"])))
    return issues


def _tickets(flow, by_id, paths, walk, top_must, top_may):
    issues = []
    ancestors = _ancestors(flow["steps"])
    for name in sorted(top_may, key=lambda item: paths[item]):
        runner = by_id[name]
        if runner["type"] != "for_each_ticket":
            continue
        if top_must is not STOPS and name not in top_must:
            issues.append(_issue(paths, name, "a path to done skips the tickets step %s, so no ticket keeps the floor." % name))
            continue
        ticket, _ = walk.sequence(runner["inputs"].get("steps") or [], False)
        if ticket is STOPS:
            continue
        executed = {item: by_id[item] for item in ticket}
        builds = {item for item, step in executed.items()
                  if step["type"] == "agent" and (step.get("inputs") or {}).get("access") == "workspace"}
        if not builds:
            issues.append(_issue(paths, name, "no ticket step of %s is a workspace agent that builds." % name))
        for check in _TICKET_CHECKS:
            ok = [item for item, step in executed.items() if step["type"] == "run_check"
                  and (step.get("inputs") or {}).get("check_id") == check]
            if not ok:
                issues.append(_issue(paths, name, "no path to done runs the check %s for each ticket." % check))
            elif not any(ancestors[item] & builds for item in ok):
                issues.append(_issue(paths, ok[0], "the check %s does not run after the build." % check))
        everywhere = dict(executed)
        if top_must is not STOPS:
            everywhere.update({item: by_id[item] for item in top_must})
        reviews = [item for item, step in executed.items()
                   if step["type"] == "review" and (step.get("inputs") or {}).get("scope") == "ticket"]
        if top_must is not STOPS:
            reviews += [item for item in top_must if by_id[item]["type"] == "review"
                        and (by_id[item].get("inputs") or {}).get("scope") == "feature" and name in ancestors[item]]
        if not reviews:
            issues.append(_issue(paths, name, "no path to done reviews every ticket: add a ticket review or a feature review after %s." % name))
        if not any(step["type"] == "gate" and "Test" in ((step.get("inputs") or {}).get("commands") or [])
                   for step in everywhere.values()):
            issues.append(_issue(paths, name, "no path to done passes a gate that runs Test."))
        accepted = any(step["type"] == "run_check" and (step.get("inputs") or {}).get("check_id") == "ticket-acceptance"
                       for step in executed.values())
        if not accepted and top_must is not STOPS:
            accepted = any(by_id[item]["type"] == "gate" and (by_id[item].get("inputs") or {}).get("cadence") == "end"
                           and "ticket-acceptance" in ((by_id[item].get("inputs") or {}).get("checks") or [])
                           for item in top_must)
        if not accepted:
            issues.append(_issue(paths, name, "no path to done runs ticket-acceptance, per ticket or in an end gate."))
    return issues


def _template(flow):
    return (mode_flow_v3 if flow.get("version") == 3 else mode_flow)(flow["flow"])


def _order_v3(flow, by_id, paths):
    """The version 3 order rules: the floor checks precede each ticket review and the end of the ticket, the base
    gate precedes the tickets, smoke precedes the build. A step comes before another when it is one of its needs
    (through any chain) and the ticket list does not put it after."""
    issues = []
    ancestors = before(flow["steps"])
    for runner in flow["steps"]:
        if runner["type"] != "for_each_ticket":
            continue
        name = runner["id"]
        executed = {item: by_id[item] for item in runner["inputs"].get("steps") or [] if item in by_id}
        if "base-gate" in by_id and "base-gate" not in ancestors[name]:
            issues.append(_issue(paths, "base-gate", "base-gate does not run before the tickets step %s." % name))
        builds = [item for item, step in executed.items() if step["type"] == "agent"
                  and (step.get("inputs") or {}).get("access") == "workspace"]
        for smoke in [item for item, step in executed.items() if step["type"] == "command"
                      and (step.get("inputs") or {}).get("name") == "Smoke"]:
            for build in builds:
                if smoke not in ancestors[build]:
                    issues.append(_issue(paths, smoke, "smoke %s does not run before the build %s." % (smoke, build)))
        reviews = [item for item, step in executed.items()
                   if step["type"] == "review" and (step.get("inputs") or {}).get("scope") == "ticket"]
        needed = {need for step in executed.values() for need in step.get("needs") or []}
        ends = [item for item, step in executed.items() if item not in needed and step.get("needs")
                and step["type"] not in ("when",) + _ASK]
        for check in _TICKET_CHECKS:
            for item in [item for item, step in executed.items() if step["type"] == "run_check"
                         and (step.get("inputs") or {}).get("check_id") == check]:
                late = [other for other in reviews if item not in ancestors[other]]
                late += [other for other in ends if other != item and item not in ancestors[other]]
                if late:
                    issues.append(_issue(paths, item, "the check %s does not run before %s." % (check, late[0])))
    return issues


def _looser(flow, template_ids):
    result = classify(_template(flow), flow)
    if flow.get("version") == 3:
        return [change for change in result["changes"] if change["class"] == "forbidden"
                and change["step"] in template_ids]
    return [change for change in result["changes"] if change["class"] in ("looser", "forbidden")
            and (change["step"] in template_ids or (change["change"] == "order" and "template" in change["why"]))]


def check(flow):
    """Return the floor issues of a version 2 or 3 flow whose schema and local graph already passed."""
    steps = flow["steps"]
    paths = {step["id"]: "$.steps[%d]" % index for index, step in enumerate(steps)}
    by_id = {step["id"]: step for step in steps}
    template = _template(flow)["steps"]
    template_ids = {step["id"] for step in template}
    issues = _asks(steps, paths, template_ids)
    for change in _looser(flow, template_ids):
        if "unsafe" not in flow:
            issues.append({"path": "$", "code": "floor", "message": "floor: the flow is looser than the %s template "
                           "and has no unsafe mark: %s" % (flow["flow"], change["why"])})
            break
    if any(step["type"] == "for_each_ticket" for step in steps):
        roots = template_ids - _owned(template)
        walk = _Walk(steps, template_ids)
        top = [step["id"] for step in steps if step["id"] in roots]
        must, may = walk.sequence(top, False)
        issues += _tickets(flow, by_id, paths, walk, must, may)
        if flow.get("version") == 3:
            issues += _order_v3(flow, by_id, paths)
    return issues
