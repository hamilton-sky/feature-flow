"""Sort the change between two Block Flows into a ratchet class. Pure: reads only its arguments."""

import re

from feature_flow.plan.block_modes import mode_flow

READ_ONLY_ROLES = ("ticket-reviewer", "flow-architect", "flow-designer", "flow-po", "flow-skeptic")
CONSULT_ROLES = ("flow-architect", "flow-designer", "flow-po")

SEVERITY = ("none", "stricter", "scope", "looser", "forbidden")
_CONTAINERS = {"build-approved": ("then", "feature"), "tickets": ("steps", "ticket")}
_TICKET_NAME = re.compile(r"[0-9]{2}-(?!\.+md)[^/\\\n]+\.md")
_OWN_FIELDS = ("version", "steps", "flow")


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


def classify(old, new, *, checks=None, tickets=()):
    """Return {"class", "changes"} for the move from flow `old` to flow `new`."""
    try:
        template = mode_flow(old.get("flow"))["steps"]
    except ValueError:
        template = []
    template_ids = {item["id"] for item in template}
    old_base, old_own = base_steps(old.get("steps", []), template)
    new_base, new_own = base_steps(new.get("steps", []), template)
    old_by = {item.get("id"): item for item in old_base}
    new_by = {item.get("id"): item for item in new_base}
    changes = []
    for step in new_base:
        ident = step.get("id")
        if ident in template_ids:
            if ident not in old_by:
                changes.append(_change(ident, "added", "forbidden", "template step %s was added" % ident))
            elif old_by[ident] != step:
                changes.append(_change(ident, "changed", "forbidden", "template step %s was changed" % ident))
        elif ident not in old_by:
            cls, why = _added(step, checks)
            changes.append(_change(ident, "added", cls, why))
        elif old_by[ident] != step or old_own.get(ident) != new_own.get(ident):
            changes.append(_change(ident, "changed", "looser", "appended step %s was changed" % ident))
    for step in old_base:
        ident = step.get("id")
        if ident not in new_by:
            if ident in template_ids:
                changes.append(_change(ident, "removed", "forbidden", "template step %s was removed" % ident))
            else:
                changes.append(_change(ident, "removed", "looser", "appended step %s was removed" % ident))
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
