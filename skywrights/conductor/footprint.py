"""A ticket's footprint: the `Touches:` paths on its header and when two footprints overlap. Batches use it to
pick small tickets that can share one build; the plan checks and the mode fit use it to read what a ticket touches.
"""

import re

from skywrights.conductor.policy import levels
from skywrights.plan.commands import paths

WILD = re.compile(r"[*?\[]")


def touches(text):
    """The path patterns on the ticket's `Touches:` header line (before its first `## `), split on commas
    and spaces, respecting quoted paths. Backticks are dropped. None when the ticket has no such line."""
    for line in text.split("\n"):
        if line.startswith("## "):
            break
        if line.startswith("Touches:"):
            value = line[len("Touches:"):].replace("`", "")
            return [p[2:] if p.startswith("./") else p for p in paths(value) if p != "—"]
    return None


def literal(pattern):
    """The part of a pattern before its first wildcard: every path it can match starts with it."""
    match = WILD.search(pattern)
    return pattern[:match.start()] if match else pattern


def overlap(first, second):
    """True when two patterns may match a common path. Judged from their literal parts, so it can say yes
    for two patterns that never meet (a safe mistake: the tickets run one after the other), never no for
    two that do."""
    a, b = literal(first), literal(second)
    return a.startswith(b) or b.startswith(a)


def disjoint(first, second):
    return not any(overlap(p, q) for p in first for q in second)


def touches_shared(patterns, shared):
    return any(overlap(p, s) for p in patterns for s in shared)


def footprint(text):
    return touches(text), levels.declared(text)[0]
