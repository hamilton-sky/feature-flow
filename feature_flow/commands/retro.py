"""Best-effort run metrics for CI. Export only known categories and counts, never free-form wake or agent text."""

import argparse
from collections import Counter
import json
import math
from pathlib import Path
import re
import sys

from feature_flow.commands import drive_result, evaluate
from feature_flow.infra import state
from feature_flow.plan import modes

ROUTES = ("auto", "quick", *modes.ORDER)
ROLES = ("architect", "designer", "po", "tester", "advisor", "user")
STATUSES = ("completed", "failed", "blocked", "paused", "planning_required", "approval_required",
            "clarification_required", "escalation_required", "verification_required", "consultation_required")
WAKE = {"done": "completed", "ask-user": "clarification_required", "replan": "planning_required",
        "time": "paused", "limit": "paused", "handoff": "paused"}
METRICS = ("duration_seconds", "tickets", "resolved", "agent_calls", "builds", "reviews", "repair_attempts",
           "plan_repairs", "assumptions", "catches", "gate_failures", "quality_guard_failures", "gate_seconds", "escalations",
           "questions_to_user", "handoffs", "takeovers")


def _drive_data(folder, feature, result):
    tickets = result.get("tickets", [])
    data = {"status": WAKE.get(result.get("reason"), "blocked"), "tickets": len(tickets),
            "resolved": sum(t.get("status") == "resolved" for t in tickets),
            "plan_repairs": len(result.get("repairs", [])), "assumptions": len(result.get("assumptions", []))}
    log = state.log_path(folder, feature)
    if not log.is_file() or log.is_symlink():
        return data
    rows = evaluate.timed(log.read_text(encoding="utf-8"))
    per, totals, human, window = evaluate.run_summary(rows)
    events = [event for _, _, event, _ in rows]
    for event in events:
        if event.startswith("MODE-") and event[5:].lower() in ROUTES:
            data["route"] = event[5:].lower()
    data.update({k: totals[k] for k in ("builds", "reviews", "catches")})
    data.update({k: human[k] for k in ("questions_to_user", "handoffs", "takeovers")})
    data["escalations"] = totals["mode_escalations"]
    data["gate_failures"] = sum(e == "GATE-FAIL" or e.endswith("-GATE-FAIL") or
                                e == "MERGE-GATE-FULL-FAIL" for e in events)
    data["quality_guard_failures"] = events.count("GUARD-FAIL")
    data["consultations"] = [e.split("-")[1].lower() for e in events if e.startswith("ASK-")
                             and e.endswith(("-GIVEN", "-USER"))]
    if window:
        data["duration_seconds"] = int((window[1] - window[0]).total_seconds())
    timing = evaluate.timing(rows, per)
    if timing and timing.get("gate_runs"):
        data["gate_seconds"] = timing["gate_runs"]["total_seconds"]
    return data


def _count(value):
    return type(value) in (int, float) and 0 <= value <= 10**12 and math.isfinite(value)


def summary(feature, result):
    status = result.get("status")
    report = {"schema": 1, "feature": feature, "status": status if status in STATUSES else "unknown"}
    for key in ("requested_route", "route"):
        value = result.get(key, result.get("selected_route") if key == "route" else None)
        if value in ROUTES:
            report[key] = value
    for key in METRICS:
        if _count(result.get(key)):
            report[key] = result[key]
    checks = result.get("verification", {})
    if isinstance(checks, dict):
        counts = {k: checks[k] for k in ("passed", "failed", "skipped") if _count(checks.get(k))}
        if counts:
            report["verification"] = counts
    consultations = result.get("consultations")
    if isinstance(consultations, list):
        roles = [r.get("role") if isinstance(r, dict) else r for r in consultations]
        report["consultations"] = dict(Counter(r for r in roles if r in ROLES))
    elif isinstance(consultations, dict):
        report["consultations"] = {k: v for k, v in consultations.items() if k in ROLES and _count(v)}
    tips = []
    if report.get("gate_failures", 0) >= 2 or report.get("repair_attempts", 0) >= 2:
        tips.append("Review repeated failures before another attempt.")
    if report.get("quality_guard_failures"):
        tips.append("Review the guard findings before editing tests or protected files.")
    if report.get("escalations"):
        tips.append("Compare the original scope with the work that triggered escalation.")
    if report.get("questions_to_user"):
        tips.append("Check whether the brief can resolve recurring questions.")
    if report.get("gate_seconds", 0) >= 300:
        tips.append("Inspect the slowest verification commands in the evaluation report.")
    report["recommendations"] = tips
    return report


def record(top, feature, result, *, drive=False):
    """Record the latest snapshot without changing the execution result."""
    try:
        if not state.plain_feature(feature) or not feature.isprintable():
            return
        folder = Path(top) / state.STATE_DIR
        target = folder / "reports" / (feature + ".json")
        if any(p.is_symlink() for p in (folder.parent, folder, target.parent)):
            return
        data = _drive_data(folder, feature, result) if drive else result
        state.state_dir(top)
        drive_result.write_json(target, summary(feature, data))
    except Exception:
        print("feature-flow: retrospective unavailable", file=sys.stderr)


def _read(folder, feature):
    latest = folder / "reports" / (feature + ".json")
    old = drive_result.path(folder, feature)
    if any(p.is_symlink() for p in (folder.parent, folder, latest.parent)):
        raise ValueError
    source = latest
    if old.is_file() and (not latest.is_file() or old.stat().st_mtime_ns > latest.stat().st_mtime_ns):
        source = old
    if source.is_symlink() or not source.is_file():
        raise ValueError
    data = json.loads(source.read_text(encoding="utf-8"))
    if data.get("feature") != feature or data.get("schema") != 1:
        raise ValueError
    if source == old:
        data = _drive_data(folder, feature, data)
    return summary(feature, data)


def render(report, fmt):
    if fmt == "json":
        return json.dumps(report, indent=2, sort_keys=True)
    name = re.sub(r"[^A-Za-z0-9._ -]", "_", report["feature"])
    title = "Feature Flow retrospective — " + name
    lines = ["### " + title, "", "| Metric | Value |", "|---|---|"] if fmt == "markdown" else [title]
    for key, value in report.items():
        if key in ("schema", "feature", "recommendations"):
            continue
        if isinstance(value, dict):
            value = ", ".join("%s %s" % pair for pair in sorted(value.items())) or "none"
        label = key.replace("_", " ").capitalize()
        lines.append("| %s | %s |" % (label, value) if fmt == "markdown" else "%-24s %s" % (label, value))
    if report["recommendations"]:
        lines += ["", "Recommendations", ""] + ["- " + tip for tip in report["recommendations"]]
    return "\n".join(lines)


def main(argv):
    parser = argparse.ArgumentParser(prog="feature-flow retro")
    parser.add_argument("feature", nargs="?")
    parser.add_argument("--format", choices=("json", "markdown", "terminal"), default="terminal")
    args = parser.parse_args(argv)
    folder = Path.cwd() / state.STATE_DIR
    try:
        feature = args.feature
        if feature is None:
            files = list((folder / "reports").glob("*.json")) + list(folder.glob("result-*.json"))
            recent = max(files, key=lambda p: p.stat().st_mtime_ns)
            feature = recent.stem if recent.parent != folder else recent.stem[len("result-"):]
        if not state.plain_feature(feature) or not feature.isprintable():
            parser.error("expected a plain feature name")
        print(render(_read(folder, feature), args.format))
    except (OSError, ValueError, TypeError, AttributeError, KeyError, RecursionError):
        print("feature-flow: no readable retrospective available", file=sys.stderr)
        if args.format == "json":
            print("null")
    return 0
