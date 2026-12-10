"""The `when` conditions of Block Flow versions 1 and 2, evaluated over the facts the conductor measured.

Pure: it reads only its arguments. A fact the boundary does not have (its key is not in `facts`) makes a condition
unknown, and an unknown condition is false, under `not` too: nothing is routed on a fact nobody measured."""

from feature_flow.plan import tickets

_LEAVES = {
    frozenset(("mode",)): "mode", frozenset(("level",)): "level", frozenset(("touches",)): "touches",
    frozenset(("ticket_field", "equals")): "ticket_field", frozenset(("decision", "choice")): "decision",
    frozenset(("review", "verdict")): "review", frozenset(("failures",)): "failures",
    frozenset(("attempt",)): "attempt", frozenset(("check", "result")): "check",
    frozenset(("diff_lines",)): "diff_lines", frozenset(("budget_spent",)): "budget_spent",
    frozenset(("consult", "outcome")): "consult",
}
_MAX_SHOWN = 5


def evaluate(condition, facts, read=None):
    """True when the condition holds over facts. `read`, when given, collects a short text for each fact the
    condition read (`failures=2`) or could not read (`touches not measured at this boundary`)."""
    return _walk(condition, facts, [] if read is None else read) is True


def _walk(condition, facts, read):
    if not isinstance(condition, dict) or not condition:
        raise ValueError("unknown Block Flow condition %r" % (condition,))
    keys = frozenset(condition)
    if keys in (frozenset(("all",)), frozenset(("any",)), frozenset(("not",))):
        return _combine(next(iter(keys)), condition[next(iter(keys))], facts, read)
    kind = _LEAVES.get(keys)
    if kind is None:
        raise ValueError("unknown Block Flow condition %r" % (condition,))
    return _LEAF[kind](condition, facts, read)


def _combine(word, operand, facts, read):
    if word == "not":
        found = _walk(operand, facts, read)
        return None if found is None else not found
    if not isinstance(operand, list) or not operand:
        raise ValueError("a Block Flow %s condition needs a non-empty list" % word)
    found = [_walk(item, facts, read) for item in operand]
    decisive = word == "any"
    if decisive in found:
        return decisive
    return None if None in found else not decisive


def _fact(facts, key, label, read):
    """(known, value): a fact the boundary does not have is noted once and unknown."""
    if key not in facts:
        read.append("%s not measured at this boundary" % label)
        return False, None
    return True, facts[key]


def _note(read, label, value):
    read.append("%s=%s" % (label, value))


def _equal(key, label):
    def leaf(condition, facts, read):
        known, value = _fact(facts, key, label, read)
        if not known:
            return None
        _note(read, label, value)
        return value == condition[label]
    return leaf


def _touches(condition, facts, read):
    known, paths = _fact(facts, "touches", "touches", read)
    if not known:
        return None
    hit = [path for path in paths if tickets.matches_sensitive(path, [condition["touches"]])]
    shown = ",".join(hit[:_MAX_SHOWN]) + (",..." if len(hit) > _MAX_SHOWN else "")
    read.append("touches %s: %s" % (condition["touches"], shown or "no changed path matches"))
    return bool(hit)


def _field(condition, facts, read):
    known, fields = _fact(facts, "ticket", "ticket_field", read)
    if not known:
        return None
    name = condition["ticket_field"]
    value = {str(key).lower(): item for key, item in fields.items()}.get(name.lower())
    read.append("ticket_field %s=%s" % (name, value if value is not None else "not set"))
    return value == condition["equals"]


def _chosen(group, key, label, field):
    def leaf(condition, facts, read):
        known, found = _fact(facts, group, label, read)
        if not known:
            return None
        value = found.get(condition[key])
        read.append("%s %s=%s" % (label, condition[key], value if value is not None else "no result yet"))
        return value == condition[field]
    return leaf


def _at_least(key, inner="at_least"):
    def leaf(condition, facts, read):
        known, value = _fact(facts, key, key, read)
        if not known:
            return None
        _note(read, key, "none" if value is None else value)
        return value is not None and value >= condition[key][inner]
    return leaf


_LEAF = {
    "mode": _equal("mode", "mode"), "level": _equal("level", "level"), "touches": _touches,
    "ticket_field": _field,
    "decision": _chosen("decisions", "decision", "decision", "choice"),
    "review": _chosen("reviews", "review", "review", "verdict"),
    "failures": _at_least("failures"), "attempt": _at_least("attempt"), "diff_lines": _at_least("diff_lines"),
    "budget_spent": _at_least("budget_spent", "at_least_percent"),
    "check": _chosen("checks", "check", "check", "result"),
    "consult": _chosen("consults", "consult", "consult", "outcome"),
}
