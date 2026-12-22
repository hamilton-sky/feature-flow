"""What a run's log says: `retro --report`, and what `retro --eval`, the retrospective and the delivery report share.

The log's time and event rows, per ticket counts, the run summary and the wall-clock timing live here so the
readers of a run's log do not need the optional evaluate module. evaluate.py imports what it uses.
"""

import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from skywrights.commands import eval_counts, stop_kinds
from skywrights.infra import envvars, git, state, suggest
from skywrights.plan import tickets

USAGE = "usage: skywrights retro <feature> --report"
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
    for row in tickets.values():  # a test first ticket's fix call after its red call is no rebuild
        if row.get("TESTFIRST-RED"):
            row["BUILD"] = max(0, row.get("BUILD", 0) - row["TESTFIRST-RED"])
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
    from skywrights.plan import block_progress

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
    plan = Path(top) / (envvars.get("dir") or "plans") / feature
    if tickets.ticket_folder(plan).is_dir():
        from skywrights.plan import reality  # plan vs reality, from the same log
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
    from skywrights.commands import delivery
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


CATCHES = FAILS + ("FOOTPRINT-FAIL", "FEATURE-FAIL", "ACCEPT-FAIL")


def parse_time(text):
    """A log time as a UTC datetime, or None: logs before 0.15.0 hold only HH:MM:SS, with no date."""
    try:
        return datetime.strptime(text.strip(), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def timed(text):
    """[(datetime or None, ticket, event, detail)] for each well formed log line."""
    rows = []
    for line in text.splitlines():
        parts = line.split(",", 2)
        if len(parts) != 3 or not parts[2].strip():
            continue
        event, _, detail = parts[2].strip().partition(" ")
        rows.append((parse_time(parts[0]), parts[1].strip(), event, detail.strip()))
    return rows


def catch_ids(rows):
    """['03 GUARD-FAIL 1', ...]: each failed check, numbered per ticket and check, in log order."""
    seen, ids = {}, []
    for _, num, event, _ in rows:
        if event in CATCHES:
            key = (num, event)
            seen[key] = seen.get(key, 0) + 1
            ids.append("%s %s %d" % (num, event, seen[key]))
    return ids


def rebuilds_by_lane(rows):
    """{lane: rebuilds after a merge conflict} for a run with lanes: a LEASE-k gives the ticket's lane."""
    lane_of, out = {}, {}
    for _, num, event, _ in rows:
        if event.startswith("LEASE-"):
            lane_of[num] = event[len("LEASE-"):]
        elif event == "REBUILD" and num in lane_of:
            out[lane_of[num]] = out.get(lane_of[num], 0) + 1
    return out


def run_summary(rows):
    plain = [(num, event, detail) for _, num, event, detail in rows]
    per_id, run, stops = summarize(plain)
    out = {}
    for num, row in per_id.items():
        if num in ("accept", "all"):  # the tester, acceptance suite and feature review use run-wide IDs
            continue
        out[num] = {
            "level": max([n for n in (1, 2, 3) if row.get("LEVEL-%d" % n)] or [0]) or None,
            "builds": row.get("BUILD", 0),
            "reviews": row.get("REVIEW", 0),
            "deferred_review": bool(row.get("REVIEW-DEFERRED")),
            "questions": row.get("ASK", 0),
            "catches": {name: row[name] for name in CATCHES if row.get(name)},
        }
    by_check = {}
    for name in CATCHES:
        count = sum(row.get(name, 0) for row in per_id.values())
        if count:
            by_check[name] = count
    user_questions = sum(1 for _, _, event, _ in rows if event.startswith("ASK-") and event.endswith("-USER"))
    times = [t for t, _, _, _ in rows if t is not None]
    return out, {
        "tickets": len(out),
        "builds": sum(row.get("BUILD", 0) for row in per_id.values()),
        "reviews": sum(row.get("REVIEW", 0) for row in per_id.values()),
        "reworked": sorted(n for n, r in out.items() if r["builds"] > 1),
        "catches": sum(by_check.values()),
        "catches_by_check": by_check,
        "lanes": any(event.startswith("LEASE-") for _, _, event, _ in rows),
        "deferred_checks": sum(int(detail or 1) for _, _, event, detail in rows if event == "DONEWHEN-DEFERRED"
                               and (detail or "1").isdigit()),
        "fast": any(event in ("REVIEW-DEFERRED", "BUDGET-FAST") for _, _, event, _ in rows),
        "gate_off": any(event == "GATE-OFF-UNSAFE" for _, _, event, _ in rows),
        "floor_relaxed": sorted({event[len("FLOOR-RELAXED-"):].lower() for _, _, event, _ in rows
                                 if event.startswith("FLOOR-RELAXED-")}),
        "rebuilds_by_lane": rebuilds_by_lane(rows),
        **eval_counts.counts((event + " " + detail).strip() for _, _, event, detail in rows),
        "depth_changes": eval_counts.depth_changes(rows),
        "mode_fit": next((detail for _, _, event, detail in rows if event == "MODE-FIT"), ""),
        "mode_escalations": sum(1 for _, _, event, _ in rows if event == "MODE-ESCALATE"),
    }, {
        "stops": [{"ticket": n, "reason": r, "kind": stop_kinds.kind(r)} for n, r in stops],
        "stops_by_kind": stop_kinds.by_kind(r for _, r in stops),
        "handoffs": run["HANDOFF"],
        "resets": run["RESET"],
        "takeovers": run["TAKEOVER"],
        "questions_to_user": user_questions,
        "guided_stops": [event[len("GUIDED-"):].lower() for _, _, event, _ in rows if event.startswith("GUIDED-")],
    }, (min(times), max(times)) if times else None


PHASE_OF = {"BUILD": "build", "CHECKS": "checks", "REVIEW": "review", "ASK": "ask", "TEST": "test",
            "STOP": "waiting", "HANDOFF": "waiting", "RESET": "waiting", "DONE": "waiting"}


def timing(rows, per):
    """Where the run's wall clock went, from the log's timestamps, which survive a reset: minutes per phase (build,
    checks, review, ask, test, waiting for the user), per ticket and per level, the slowest ticket and its biggest
    phase, how often the gate ran the whole Test command per ticket, and the gate's minutes per command (from its
    GATE-TIME lines). None for a log without dates."""
    stamped = [r for r in rows if r[0] is not None]
    if len(stamped) < 2:
        return None
    by_kind, by_ticket, kind, num = {}, {}, "waiting", "-"
    for (t, n, event, _), (t2, _, _, _) in zip(stamped, stamped[1:]):
        if event in PHASE_OF:
            kind = PHASE_OF[event]
            num = n if kind in ("build", "checks", "review", "ask") else "-"
        elif event in ("START", "TAKEOVER"):
            kind, num = "waiting", "-"
        minutes = (t2 - t).total_seconds() / 60
        by_kind[kind] = by_kind.get(kind, 0) + minutes
        if num != "-" and num in per:
            row = by_ticket.setdefault(num, {})
            row[kind] = row.get(kind, 0) + minutes
    by_level = {}
    for n, row in by_ticket.items():
        level = str(per[n].get("level") or "none")
        by_level[level] = by_level.get(level, 0) + sum(row.values())
    full = {}
    for _, n, event, _ in rows:
        if event in ("GATE-FULL", "MERGE-GATE-FULL-PASS", "MERGE-GATE-FULL-FAIL"):
            full[n] = full.get(n, 0) + 1
    gate_seconds = {}
    for _, _, event, detail in rows:
        if event == "GATE-TIME":
            for part in detail.split():
                name, _, value = part.partition("=")
                if value.isdigit():
                    gate_seconds[name] = gate_seconds.get(name, 0) + int(value)
    gate_runs = [sum(int(v) for v in re.findall(r"=(\d+)", detail)) for _, _, event, detail in rows
                 if event == "GATE-TIME"]
    slowest = None
    if by_ticket:
        n = max(by_ticket, key=lambda k: sum(by_ticket[k].values()))
        slowest = {"ticket": n, "minutes": round(sum(by_ticket[n].values())),
                   "most_in": max(by_ticket[n], key=by_ticket[n].get)}
    whole = (stamped[-1][0] - stamped[0][0]).total_seconds() / 60
    return {"wall_minutes": round(whole), "by_phase": {k: round(v) for k, v in sorted(by_kind.items())},
            "by_ticket": {n: {k: round(v) for k, v in sorted(row.items())} for n, row in sorted(by_ticket.items())},
            "by_level": {k: round(v) for k, v in sorted(by_level.items())}, "slowest": slowest,
            "full_test_runs": dict(sorted(full.items())),
            "gate_minutes": {k: round(v / 60.0, 1) for k, v in sorted(gate_seconds.items())},
            "gate_runs": spread(gate_runs),
            "finding_to_fix": finding_to_fix(stamped)}


def spread(seconds):
    """{runs, median and longest seconds} of a list of durations, or None when it is empty."""
    if not seconds:
        return None
    ordered = sorted(seconds)
    mid = len(ordered) // 2
    median = ordered[mid] if len(ordered) % 2 else (ordered[mid - 1] + ordered[mid]) / 2.0
    return {"runs": len(ordered), "median_seconds": round(median), "longest_seconds": ordered[-1],
            "total_seconds": sum(ordered)}


VERIFIED = ("VERDICT-PASS", "REVIEW-DEFERRED", "FEATURE-PASS")  # a ticket's work passed (or, deferred, its checks did)
BACK_AT_REVIEW = ("REVIEW", "REVIEW-DEFERRED")  # the fixed work reached a reviewer, or would have


def finding_to_fix(stamped):
    """How long each finding (a failed check or a review that sent the ticket back, CATCHES) took to fix: minutes
    until the ticket's work reached a review again, and until it passed one (VERIFIED). A finding with no pass after
    it is counted as open. None when the run had no findings."""
    found = []
    for i, (t, num, event, _) in enumerate(stamped):
        if event not in CATCHES:
            continue
        review = fixed = None
        for t2, num2, event2, _ in stamped[i + 1:]:
            if num2 != num:
                continue
            if review is None and event2 in BACK_AT_REVIEW:
                review = (t2 - t).total_seconds() / 60
            if event2 in VERIFIED:
                fixed = (t2 - t).total_seconds() / 60
                break
        found.append({"ticket": num, "check": event, "to_review": None if review is None else round(review, 1),
                      "to_fix": None if fixed is None else round(fixed, 1)})
    if not found:
        return None
    fixed = [f["to_fix"] for f in found if f["to_fix"] is not None]
    back = [f["to_review"] for f in found if f["to_review"] is not None]
    middle = lambda xs: sorted(xs)[len(xs) // 2] if xs else None
    return {"findings": len(found), "open": sum(1 for f in found if f["to_fix"] is None),
            "median_to_review_minutes": middle(back), "median_to_fix_minutes": middle(fixed),
            "longest_to_fix_minutes": max(fixed) if fixed else None, "each": found}
