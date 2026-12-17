"""The `Floor:` line a ticket the conductor writes (an acceptance fix, a feature review fix) takes from the plan.

A fix ticket is written by the conductor, not planned, so it has no `Floor:` line of its own. When the feature changes
feature-flow's own code, the fix usually lands in that code too, and without `Floor: allow flow-edit` the trusted
runner (`scripts/flow-trust.py`) and the conductor's code check stop the run on it. So a fix ticket inherits that one
allowance, and only from a ticket of the approved plan: never `skip` or another category, and never from an earlier
fix ticket. The plan's tickets are read as committed, where the floor guard keeps their text frozen outside the
Status line and the Answer (`ticket-edit`), so a builder cannot grant it.
"""

import re

from feature_flow.conductor.errors import Stop
from feature_flow.conductor.policy import engineering
from feature_flow.infra import git, state
from feature_flow.plan import tickets
from feature_flow.verify import floorguard, proof

# the names the conductor gives the tickets it writes (end.py, phases/final.py)
WRITTEN = re.compile(r"^\d+-(acceptance|feature-review)-fixes-\d+$")


def require_authorized(ws, source, log=""):
    """An exact digest covers retries on approved tickets, never a newly generated ticket."""
    if "approved_inputs" in ws.all:
        extra = " Private diagnostics: " + log if log else ""
        raise Stop(engineering.APPROVAL + " A new %s fix ticket would change the approved plan." % source + extra)


def flow_edit_source(folder):
    """The name of the first planned ticket in folder whose committed text allows flow-edit, or "" when none does."""
    for path in tickets.ticket_files(str(folder)):
        if WRITTEN.match(tickets.name(path)):
            continue
        shown = git._git("show", "HEAD:%s" % proof.repo_relative(path), check=False)
        if shown.returncode == 0 and "flow-edit" in floorguard.allow_line(shown.stdout).split():
            return tickets.name(path)
    return ""


def lines(folder):
    """(the header line, the paragraph for the body) a fix ticket in folder takes, or ("", "") when the plan allows
    no flow-edit."""
    source = flow_edit_source(folder)
    if not source:
        return "", ""
    return ("Floor: allow flow-edit\n",
            "The plan lets this feature change feature-flow's own code (`%s` allows `flow-edit`), so this ticket "
            "allows that too, and nothing else: never the run state in `.feature-flow/state/`, and never "
            "`scripts/flow-trust.py`.\n\n" % source)


def record_verified(ws, source, revision):
    """Attach the accepted revision to the resolved generated tickets covered by this check."""
    event = {"acceptance": "ACCEPT-REPAIR-PROOF", "feature-review": "FEATURE-REPAIR-PROOF"}[source]
    folder = tickets.ticket_folder(ws.plan)
    prior = {(name, detail) for _, name, detail in state.parse_log(state.read_text(ws.log_file) or "")}
    for path in tickets.ticket_files(str(folder)):
        match = WRITTEN.fullmatch(tickets.name(path))
        if not match or match[1] != source:
            continue
        detail = "%s %s" % (tickets.number(path), revision)
        if (event, detail) in prior:
            continue
        shown = git._git("show", "%s:%s" % (revision, proof.repo_relative(path)), check=False)
        if shown.returncode == 0 and tickets.status_of_text(shown.stdout) in tickets.DONE:
            ws.log("%s %s" % (event, detail))
