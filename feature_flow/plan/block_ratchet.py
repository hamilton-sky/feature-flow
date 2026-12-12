"""Sort the change between two Block Flows into a ratchet class. Pure: reads only its arguments."""

import re

from feature_flow.plan.block_modes import mode_flow
from feature_flow.plan.block_context import context_of
from feature_flow.plan.block_modes_v3 import mode_flow_v3

READ_ONLY_ROLES = ("ticket-reviewer", "flow-architect", "flow-designer", "flow-po", "flow-skeptic")
CONSULT_ROLES = ("flow-architect", "flow-designer", "flow-po")

SEVERITY = ("none", "stricter", "scope", "looser", "forbidden")
_CONTAINERS = {"build-approved": ("then", "feature"), "tickets": ("steps", "ticket")}
_TICKET_NAME = re.compile(r"[0-9]{2}-(?!\.+md)[^/\\\n]+\.md")
_OWN_FIELDS = ("version", "steps", "flow")
_FLOOR_V3 = ("smoke", "base-gate", "floor-guard", "footprint", "test-first")
_CHECKS_V3 = ("run_check", "gate", "command")
_TESTERS = ("tester",)
_STRICTER_V3 = ("scout", "acceptance_run", "fix_tickets", "handoff")
_LOOSER_V3 = ("brainstorm", "plan_repair")
_READ_CONSULTS_V3 = ("architect", "designer", "po")


def base_steps(steps, template):
    """Strip only appended ownership links. Every built-in field and link must still match."""
    by_id = {item["id"]: item["inputs"] for item in template}
    base = []
    ownership = {}
    for step in steps:
        ident = step.get("id")
        if ident in _CONTAINERS and ident in by_id:
            key, scope = _CONTAINERS[ident]
            existing = by_id[ident][key]
            inputs = step.get("inputs")
            supplied = inputs.get(key, []) if isinstance(inputs, dict) else None
            if isinstance(supplied, list) and supplied[:len(existing)] == existing:
                extra = supplied[len(existing):]
                ownership.update((child, scope) for child in extra if child not in by_id)
                kept = existing + [child for child in extra if child in by_id]
                step = dict(step, inputs=dict(inputs, **{key: kept}))
        base.append(step)
    return base, ownership


def _change(step, change, cls, why):
    return {"step": step, "change": change, "class": cls, "why": why}


def _added(step, checks):
    """The class of appending this step, and why."""
    ident, kind = step.get("id"), step.get("type")
    inputs = step.get("inputs") if isinstance(step.get("inputs"), dict) else {}
    if kind == "run_check":
        if checks is None or inputs.get("check_id") in checks:
            return "stricter", "step %s appends a registered run_check" % ident
        return "forbidden", "step %s names check %s, which is not registered" % (ident, inputs.get("check_id"))
    if kind == "review":
        if inputs.get("scope") == "ticket":
            return "stricter", "step %s appends a review of every ticket" % ident
        return "looser", "step %s appends a review the ratchet table does not name" % ident
    if kind == "agent":
        role, access = inputs.get("role"), inputs.get("access")
        if access == "workspace" or role not in CONSULT_ROLES:
            return "forbidden", "step %s appends an agent that may write or is not a consult role" % ident
        if access == "read":
            return "stricter", "step %s appends a read-only consult of %s" % (ident, role)
        return "looser", "step %s appends an agent with access %r" % (ident, access)
    if kind in ("when", "ask_human"):
        return "stricter", "step %s appends a %s" % (ident, kind)
    if kind == "decide":
        if inputs.get("by") in READ_ONLY_ROLES:
            return "stricter", "step %s appends a decision by the read-only role %s" % (ident, inputs.get("by"))
        return "forbidden", "step %s appends a decision by %s, which may write" % (ident, inputs.get("by"))
    return "forbidden", "step %s appends a step of type %s" % (ident, kind)


def _order_changes(old_base, new_base, template_ids):
    """Changes to the position of steps: the template's order is fixed, appended steps keep theirs."""
    out = []
    old_ids = [item.get("id") for item in old_base]
    new_ids = [item.get("id") for item in new_base]
    common = [ident for ident in dict.fromkeys(new_ids) if ident in old_ids]
    old_common = [ident for ident in dict.fromkeys(old_ids) if ident in new_ids]
    for fixed, cls, what in ((True, "forbidden", "template"), (False, "looser", "appended")):
        left = [ident for ident in common if (ident in template_ids) == fixed]
        right = [ident for ident in old_common if (ident in template_ids) == fixed]
        if left != right:
            out.append(_change(None, "order", cls, "the order of the %s steps changed" % what))

    def misplaced(ids):
        last = max((n for n, ident in enumerate(ids) if ident in template_ids), default=-1)
        return [ident for ident in ids[:last] if ident not in template_ids]

    for ident in misplaced(new_ids):
        if ident not in misplaced(old_ids):
            out.append(_change(ident, "order", "forbidden", "step %s comes before a template step" % ident))
    return out


def _flow_fields(old, new):
    out = []
    if old.get("flow") != new.get("flow"):
        out.append(_change(None, "flow", "forbidden", "the flow's mode changed from %r to %r" % (old.get("flow"), new.get("flow"))))
    for key in ("unsafe", "adopt"):
        had, has = key in old, key in new
        if had and not has:
            out.append(_change(None, "flow", "stricter", "the %s mark was removed" % key))
        elif has and not had:
            cls = "forbidden" if key == "unsafe" else "looser"
            out.append(_change(None, "flow", cls, "the %s mark was added" % key))
        elif had and old[key] != new[key]:
            out.append(_change(None, "flow", "looser", "the %s mark changed" % key))
    for key in sorted((set(old) | set(new)) - set(_OWN_FIELDS) - {"unsafe", "adopt"}):
        if old.get(key) != new.get(key):
            out.append(_change(None, "flow", "looser", "the flow field %s changed, which the table does not name" % key))
    return out


def _base_v3(steps, template):
    """Like base_steps for version 3: the children of a container are not compared, each step is."""
    by_id = {item["id"]: item["inputs"] for item in template}
    base = []
    ownership = {}
    for step in steps:
        ident = step.get("id")
        inputs = step.get("inputs")
        if ident in _CONTAINERS and ident in by_id and isinstance(inputs, dict):
            key, scope = _CONTAINERS[ident]
            supplied = inputs.get(key)
            if isinstance(supplied, list):
                ownership.update((child, scope) for child in supplied if child not in by_id)
                step = dict(step, inputs=dict(inputs, **{key: []}))  # a removed or moved child is its own change
        base.append(step)
    return base, ownership


def _core_v3(step):
    """A template step without what a version 3 flow may change: its links, its context and the tester's after_ticket."""
    core = {key: value for key, value in step.items() if key != "needs"}
    if isinstance(core.get("inputs"), dict):
        dropped = ("after_ticket", "context") if step.get("type") == "tester" else ("context",)
        core["inputs"] = {key: value for key, value in core["inputs"].items() if key not in dropped}
    return core


def _context_changes(old_steps, new_steps):
    """One looser change for each step id whose context was added, changed or removed."""
    old = {item.get("id"): context_of(item) for item in old_steps if isinstance(item.get("inputs"), dict)}
    new = {item.get("id"): context_of(item) for item in new_steps if isinstance(item.get("inputs"), dict)}
    out = []
    for ident in sorted(set(old) | set(new), key=str):
        had, has = old.get(ident), new.get(ident)
        if had != has:
            how = "added" if had is None else "removed" if has is None else "changed"
            out.append(_change(ident, "context", "looser", "the context of step %s was %s" % (ident, how)))
    return out


def _after(step):
    inputs = step.get("inputs")
    return inputs.get("after_ticket") if isinstance(inputs, dict) else None


def _added_v3(step, checks):
    ident, kind = step.get("id"), step.get("type")
    inputs = step.get("inputs") if isinstance(step.get("inputs"), dict) else {}
    if kind in _STRICTER_V3:
        return "stricter", "step %s appends a %s" % (ident, kind)
    if kind == "consult":
        if inputs.get("role") in _READ_CONSULTS_V3:
            return "stricter", "step %s appends a read-only consult of %s" % (ident, inputs.get("role"))
        return "forbidden", "step %s appends a consult of %s, which is not a read-only role" % (ident, inputs.get("role"))
    if kind == "tester":
        return "scope", "step %s appends a tester" % ident
    if kind in _LOOSER_V3:
        return "looser", "step %s appends a %s, which the ratchet table does not rank as stricter" % (ident, kind)
    return _added(step, checks)


def before(steps):
    """{id: the ids it comes after}: through any chain of needs, and the ticket list does not put it after."""
    needs = {item.get("id"): [n for n in (item.get("needs") or []) if isinstance(n, str)] for item in steps}
    found = {}

    def climb(name, path):
        if name not in found:
            found[name] = set()
            for other in needs.get(name, []):
                if other in needs and other not in path:
                    found[name] |= {other} | climb(other, path | {name})
        return found[name]

    for name in needs:
        climb(name, frozenset())
    listed = next((item["inputs"].get("steps") for item in steps if item.get("id") == "tickets"
                   and isinstance(item.get("inputs"), dict)), None)
    place = {child: index for index, child in enumerate(listed if isinstance(listed, list) else [])}
    return {name: {first for first in firsts if place.get(first, -1) <= place.get(name, 10 ** 9)}
            for name, firsts in found.items()}


def _moves_v3(old, new, template_ids, kinds):
    """The template steps whose place in the flow changed. A floor step is an anchor: the other step moved."""
    before_old, before_new = before(old), before(new)
    out = {}
    for later in before_old:
        for first in sorted(before_old[later], key=str):
            if later not in template_ids or first not in template_ids or later not in before_new:
                continue
            if first in before_new[later]:
                continue
            if first in _FLOOR_V3 and later in _FLOOR_V3:
                cls, mover, why = "forbidden", first, "floor step %s no longer comes before floor step %s" % (first, later)
            elif "tester" in (kinds.get(first), kinds.get(later)):
                mover = first if kinds.get(first) == "tester" else later
                cls, why = "scope", "the tester moved against step %s" % (later if mover == first else first)
            else:
                earlier = later not in _FLOOR_V3 and (first in _FLOOR_V3 or kinds.get(later) in _CHECKS_V3)
                mover = later if earlier else first
                other = first if earlier else later
                cls = "stricter" if earlier and kinds.get(later) in _CHECKS_V3 else "looser"
                why = "step %s moved %s step %s" % (mover, "before" if earlier else "after", other)
            out[(mover, why)] = _change(mover, "order", cls, why)
    return list(out.values())


def classify(old, new, *, checks=None, tickets=()):
    """Return {"class", "changes"} for the move from flow `old` to flow `new`."""
    v3 = old.get("version") == 3
    try:
        template = (mode_flow_v3 if v3 else mode_flow)(old.get("flow"))["steps"]
    except ValueError:
        template = []
    template_ids = {item["id"] for item in template}
    old_base, old_own = (_base_v3 if v3 else base_steps)(old.get("steps", []), template)
    new_base, new_own = (_base_v3 if v3 else base_steps)(new.get("steps", []), template)
    old_by = {item.get("id"): item for item in old_base}
    new_by = {item.get("id"): item for item in new_base}
    changes = []
    for step in new_base:
        ident = step.get("id")
        if ident in template_ids:
            if ident not in old_by:
                changes.append(_change(ident, "added", "forbidden", "template step %s was added" % ident))
            elif (_core_v3(old_by[ident]) != _core_v3(step)) if v3 else old_by[ident] != step:
                changes.append(_change(ident, "changed", "forbidden", "template step %s was changed" % ident))
            elif v3 and ident in _TESTERS and _after(old_by[ident]) != _after(step):
                changes.append(_change(ident, "changed", "scope", "the tester's after_ticket changed"))
        elif ident not in old_by:
            cls, why = (_added_v3 if v3 else _added)(step, checks)
            if v3 and cls == "stricter" and context_of(step) is not None:
                continue  # the step's context is the looser change that stands for it
            changes.append(_change(ident, "added", cls, why))
        elif old_by[ident] != step or old_own.get(ident) != new_own.get(ident):
            changes.append(_change(ident, "changed", "looser", "appended step %s was changed" % ident))
    for step in old_base:
        ident = step.get("id")
        if ident not in new_by:
            if ident in template_ids and (not v3 or ident in _FLOOR_V3):
                changes.append(_change(ident, "removed", "forbidden", "template step %s was removed" % ident))
            elif ident in template_ids:
                changes.append(_change(ident, "removed", "looser", "template step %s was removed" % ident))
            else:
                changes.append(_change(ident, "removed", "looser", "appended step %s was removed" % ident))
    if v3:
        kinds = {item.get("id"): item.get("type") for item in old_base}
        changes.extend(_moves_v3(old.get("steps", []), new.get("steps", []), template_ids, kinds))
        changes.extend(_context_changes(old.get("steps", []), new.get("steps", [])))
    else:
        changes.extend(_order_changes(old_base, new_base, template_ids))
    seen = set()
    for step in new_base:
        ident = step.get("id")
        if ident in seen:
            changes.append(_change(ident, "duplicate", "forbidden", "step id %s appears more than once" % ident))
        seen.add(ident)
    for child in new_own:
        if child not in new_by and child not in old_own:
            changes.append(_change(child, "link", "looser", "ownership link to %s names no step" % child))
    changes.extend(_flow_fields(old, new))
    for name in sorted(tickets):
        if _TICKET_NAME.fullmatch(name):
            changes.append(_change(None, "ticket", "scope", "ticket %s is new" % name))
        else:
            changes.append(_change(None, "ticket", "looser", "%s is not a NN-slug.md ticket file name" % name))
    worst = max((item["class"] for item in changes), key=SEVERITY.index, default="none")
    return {"class": worst, "changes": changes}
