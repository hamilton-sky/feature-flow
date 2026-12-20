"""feature-flow report <feature>: what a run did, read from its log.

usage: feature-flow report <feature>
Reads .feature-flow/state/flow-<feature>.log (one `time,ticket,EVENT` line per step, the time in UTC) and prints, per
ticket, how many times it was built and reviewed and which checks failed, then the run's STOPs, resets
and handoffs, then plan vs reality (feature_flow/plan/reality.py): what each ticket planned to change next to what its
build changed. Read-only. It cannot see a trust-runner STOP (the runner stops before the conductor
logs anything): the session's own output shows those, so count them by hand.
"""

import os
import sys
from pathlib import Path

from feature_flow.infra import git, state, suggest
from feature_flow.plan import tickets

USAGE = "usage: feature-flow report <feature>"
FAILS = ("GATE-FAIL", "GUARD-FAIL", "DONEWHEN-FAIL", "ACCEPT-GATE-FAIL", "TESTFIRST-FAIL", "VERDICT-FAIL")
RUN_EVENTS = ("START", "TAKEOVER", "RESET", "HANDOFF", "STOP")
ACCEPTANCE_EVENTS = {
    "TEST-WRITTEN": "Tester committed the acceptance tests and the pre-build run failed as required.",
    "TEST-FIXED": "Tester revised the disputed tests. The feature suite still needs to run.",
    "TEST-REWORK": "Tester work did not pass its checks.",
    "ACCEPT-GATE-PASS": "Mapped ticket check passed.",
    "ACCEPT-GATE-FAIL": "Mapped ticket check failed.",
    "ACCEPT-GATE-SKIP": "Mapped ticket check skipped.",
    "ACCEPT-GATE-REFERRED": "Mapped check failed. Reviewer must assess failures outside the product owner's ruling.",
    "ACCEPT-TICKET-PASS": "Feature suite passed in an advisory run for the ticket reviewer.",
    "ACCEPT-TICKET-FAIL": "Feature suite failed in an advisory run. Reviewer must judge which failures apply.",
    "RULING-TEST": "Product owner disputed the test. See the ticket's Consulted section for the ruling.",
    "RULING-CODE": "Product owner upheld the test. Builder must correct the code. See the ticket's Consulted section.",
    "ACCEPT-PASS": "Final feature acceptance suite passed.",
    "ACCEPT-FAIL": "Final feature acceptance suite failed.",
}


def summarize(rows):
    """(per-ticket dict in first-seen order, run-level counts, STOP reasons)."""
    tickets = {}
    run = {name: 0 for name in RUN_EVENTS}
    stops = []
    for num, event, detail in rows:
        if event in RUN_EVENTS:
            run[event] += 1
            if event == "STOP":
                stops.append((num, detail or "(no reason logged)"))
        if num in ("", "-") or event in RUN_EVENTS:
            continue
        row = tickets.setdefault(num, {})
        row[event] = row.get(event, 0) + 1
    return tickets, run, stops


def render(feature, rows):
    tickets, run, stops = summarize(rows)
    unsafe = any(event == "GATE-OFF-UNSAFE" for _, event, _ in rows)
    relaxed = sorted({event[len("FLOOR-RELAXED-"):].lower() for _, event, _ in rows if event.startswith("FLOOR-RELAXED-")})
    out = ["report for %s: %d log line(s)%s%s" % (feature, len(rows), ", gate off (unsafe)" if unsafe else "",
                                                   ", floor relaxed: %s" % ", ".join(relaxed) if relaxed else ""), ""]
    if tickets:
        out.append("ticket  level  builds  reviews  single  quick-gate  full-gate  failures")
        for num, row in tickets.items():
            fails = ", ".join("%s x%d" % (name, row[name]) for name in FAILS if row.get(name))
            level = max([n for n in (1, 2, 3) if row.get("LEVEL-%d" % n)] or [0])
            out.append("%-6s  %5s  %6d  %7d  %6d  %10d  %9d  %s"
                       % (num, level or "-", row.get("BUILD", 0), row.get("REVIEW", 0),
                          row.get("REVIEW-SMALL", 0) + row.get("REVIEW-SINGLE", 0),
                          row.get("GATE-QUICK", 0), row.get("GATE-FULL", 0), fails or "none"))
        reworked = [n for n, row in tickets.items() if row.get("BUILD", 0) > 1]
        followups = [n for n, row in tickets.items() if row.get("PASS-FOLLOWUPS")]
        out += ["", "tickets built more than once (reworked): %s" % (", ".join(reworked) or "none")]
        if followups:
            out.append("tickets passed with follow-ups (see the plan's followups.md): %s" % ", ".join(followups))
    else:
        out.append("no ticket events yet")
    decisions = []
    for num, event, detail in rows:
        if event in ACCEPTANCE_EVENTS:
            scope = "Feature" if num == "accept" else "Ticket %s" % num
            line = "  %s — %s" % (scope, ACCEPTANCE_EVENTS[event])
            decisions.append(line + (" " + detail if detail else ""))
    out += ["", "Acceptance decisions"] + (decisions or ["  No acceptance decision recorded in this log."])
    out += ["", "starts %d, takeovers %d, resets %d, handoffs %d, stops %d"
            % (run["START"], run["TAKEOVER"], run["RESET"], run["HANDOFF"], run["STOP"])]
    for num, reason in stops:
        out.append("  STOP at ticket %s: %s" % (num, reason))
    out += ["", "trust-runner STOPs are not in this log: count them from the session by hand"]
    return "\n".join(out) + "\n"


def block_flow(top, feature):
    """The Block Flow part: a line per route and per change of version 2 evidence, else nothing."""
    from feature_flow.plan import block_progress

    flow = block_progress.collect(top, feature)
    if "routes" not in flow:
        return ""
    lines = ["", "Block Flow"]
    lines += ["route %s -> %s by %s (ticket %s)" % (row["step"], row["selected"], row["by"], row["ticket"] or "-")
              for row in flow["routes"]]
    lines += ["change %s %s %s" % (row["class"], row["digest"][:12], row["outcome"]) for row in flow["changes"]]
    return "\n".join(lines) + "\n"


def main(argv, out=None, err=None):
    out = out or sys.stdout
    err = err or sys.stderr
    if len(argv) != 1 or argv[0].startswith("-"):
        err.write(USAGE + "\n")
        return 2
    feature = argv[0]
    top = git.toplevel()
    if top is None:
        err.write("not inside a git repo\n")
        return 2
    path = state.log_path(Path(top) / state.STATE_DIR, feature)
    text = state.read_text(path)
    if text is None:
        err.write("no run log for %s (%s)\n" % (feature, path))
        err.write(suggest.hint(feature, [p.name[5:-4] for p in path.parent.glob("flow-*.log")]))
        return 2
    out.write(render(feature, state.parse_log(text)))
    plan = Path(top) / (os.environ.get("FLOW_DIR") or "plans") / feature
    if tickets.ticket_folder(plan).is_dir():
        from feature_flow.plan import reality  # plan vs reality, from the same log
        out.write("\n" + reality.text(*reality.collect(plan, state.parse_log(text))))
        try:
            net = reality.net_change(Path(top), feature, plan)
        except (OSError, RuntimeError, ValueError):
            net = None
        if net is None:
            out.write("Integrated net change unavailable (feature baseline could not be verified).\n")
        else:
            base, paths = net
            out.write("Integrated net change from %s to HEAD (outside the plan)\n" % base[:12])
            out.write("".join("  %s\n" % path for path in sorted(paths)) if paths else "  no changed paths\n")
    from feature_flow.commands import delivery
    try:
        saved = delivery.read(Path(top), feature) if state.plain_feature(feature) else None
        if saved and saved.get("approvals"):
            approved = saved["approvals"][-1]
            scope = approved["approved_scope"]
            out.write("\nDelivery %s from %s, %d amendment(s)\n" % (
                saved["delivery_id"], saved["approvals"][0]["reviewed_revision"], len(saved["approvals"]) - 1))
            out.write("Approved tickets " + ", ".join(scope) + "\n")
            present = {tickets.number(p) for p in tickets.ticket_files(tickets.ticket_folder(plan))}
            if present != set(scope):
                out.write("Warning — ticket inventory differs from approved scope\n")
            run = state.load(state.state_path(path.parent, feature))
            if run.get("review_conflict") or run.get("review_correction"):
                out.write("Unresolved review conflict. See the private review history.\n")
            if run.get("review_repairs"):
                out.write("Outstanding review findings in review-history/%s/ " % feature + run["review_repairs"] + "\n")
            if run.get("deferred"):
                out.write("Pending reviews " + ", ".join(v.split(":")[0] for v in run["deferred"].split()) + "\n")
    except (OSError, ValueError):
        out.write("Delivery history unavailable. Restore the matching checkpoint.\n")
    out.write(block_flow(top, feature))
    return 0
