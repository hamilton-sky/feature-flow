"""Why a run stopped: the work, the plan, the budget, a question, or the flow itself.

A stop the user had to answer costs their time. Some are the point of the harness (the work keeps failing its
checks, the plan has a gap, the budget is spent, an agent asks the user), and the rest are feature-flow's own
friction: state, trust, install and bookkeeping stops that a better flow would not have raised. The eval counts
those as `flow` stops, and the aim is none. Judged from the STOP reason's words, so an unknown reason counts as
`flow`: a new kind of stop shows up as friction until it is named here.
"""

import re

KINDS = (
    ("work", re.compile(r"still fails the|still unresolved after|after \d+ attempt|failed the test-first check the "
                        r"same way|review failed \d+ times|round limit|story review .*fail", re.IGNORECASE)),
    ("plan", re.compile(r"fix the plan|replan-prompt|re-plan|Touches line is likely|plan has a gap|repair",
                        re.IGNORECASE)),
    ("budget", re.compile(r"over the time budget", re.IGNORECASE)),
    ("question", re.compile(r"asks you|question for you|Consulted \(user\)|waits for the user's yes|a person answers",
                            re.IGNORECASE)),
)
ORDER = ("work", "plan", "budget", "question", "flow")


def kind(reason):
    """The kind of one STOP reason: work, plan, budget, question, or flow (anything else)."""
    for name, pattern in KINDS:
        if pattern.search(reason or ""):
            return name
    return "flow"


def by_kind(reasons):
    """{kind: count} over the STOP reasons, every kind present (0 when none)."""
    counts = dict.fromkeys(ORDER, 0)
    for reason in reasons:
        counts[kind(reason)] += 1
    return counts


def note(counts):
    """`(2 flow, 1 work; the aim is 0 flow)`, or "" when there were no stops."""
    if not sum(counts.values()):
        return ""
    parts = ["%d %s" % (counts[k], k) for k in ORDER if counts.get(k)]
    return " (%s; the aim is 0 flow)" % ", ".join(parts)
