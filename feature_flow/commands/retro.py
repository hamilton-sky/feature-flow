"""Best-effort run metrics for CI. Export only known categories and counts, never free-form wake or agent text."""

import argparse
from collections import Counter
import json
import math
from pathlib import Path
import re
import sys

from feature_flow.commands import drive_result, evaluate
from feature_flow.infra import plan_lock, state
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


ACTIONS = {
    "preflight_failed": ("Fix the project check or runner setup reported by preflight before restarting.",
                         "Local run result"),
    "coverage_failed": ("Correct the missing requirement-to-check links and rerun coverage validation.",
                        "Local run result"),
    "plan_review_failed": ("Revise the draft using the local plan-review findings, then request independent review again.",
                           ".feature-flow/state/plan-review-<feature>.json"),
    "review_limit": ("Inspect the last review findings, address the unresolved findings, then decide how to resume.",
                     ".feature-flow/state/flow-<feature>.findings or the lane findings named by the driver handoff"),
    "verification_failed": ("Inspect the first failed check in the gate log and fix its cause before resuming.",
                            "Local gate log"),
    "plan_required": ("Inspect the run result for the planning blocker and prepare or revise the plan.",
                      "Local run result"),
    "approval_required": ("Review the current plan and project checks before supplying approval.",
                          "Local run result"),
    "clarification_required": ("Answer the pending question before continuing.", "Local run result or driver handoff"),
    "route_escalation": ("Review the work that exceeded the selected route before approving a deeper route.",
                         "Local run result or driver handoff"),
    "paused": ("Check the local result for the pause reason and resume when ready.", "Local run result or driver handoff"),
    "blocked": ("Inspect the local result for the blocker before retrying.", "Local run result or driver handoff"),
}
STATUS_REASON = {"planning_required": "plan_required", "approval_required": "approval_required",
                 "clarification_required": "clarification_required", "escalation_required": "route_escalation",
                 "paused": "paused", "blocked": "blocked", "failed": "blocked"}


def _review_limit(text):
    if not isinstance(text, str):
        return None
    return re.search(r"still fails the [^\n]*review[^\n]* after (\d+) round\(s\)"
                     r"|feature review of [^\n]* still fails after (\d+) round\(s\)"
                     r"|review failed (\d+) times|(?:max(?:imum)?[ -]review|review limit)[^\n]*?\d+/(\d+)",
                     text, re.IGNORECASE)


def _drive_outcome(result):
    tickets = result.get("tickets", [])
    data = {"status": WAKE.get(result.get("reason"), "blocked"), "operation": "drive", "tickets": len(tickets),
            "resolved": sum(t.get("status") == "resolved" for t in tickets),
            "plan_repairs": len(result.get("repairs", [])), "assumptions": len(result.get("assumptions", []))}
    if result.get("reason") == "stop":
        wake_text = result.get("text")
        match = _review_limit(wake_text)
        if match or (isinstance(wake_text, str) and "at its review limit" in wake_text):
            data["terminal_reason"] = "review_limit"
            prefix = re.match(r"(\d{1,8})-|lane \d+ blocked on ticket (\d{1,8})\b", wake_text)
            ticket = next((number for number in prefix.groups() if number), None) if prefix else None
            if ticket and any(item.get("num") == ticket for item in tickets):
                data["affected_ticket"] = ticket
            if match:
                data["review_round_limit"] = int(next(part for part in match.groups() if part)[:12])
    return data


def _drive_data(folder, feature, result):
    data = _drive_outcome(result)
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


def _snapshot(feature, result):
    status = result.get("status")
    status = status if status in STATUSES else "unknown"
    report = {"schema": 1, "feature": feature, "status": status}
    for key in ("requested_route", "route"):
        value = result.get(key, result.get("selected_route") if key == "route" else None)
        if value in ROUTES:
            report[key] = value
    if result.get("operation") in ("run", "resume", "drive"):
        report["operation"] = result["operation"]
    if report.get("operation") == "drive":
        report["feature_accepted"] = status == "completed"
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
    reason = result.get("terminal_reason")
    if result.get("preflight") == "failed":
        reason = "preflight_failed"
    elif result.get("coverage") == "failed":
        reason = "coverage_failed"
    elif not isinstance(reason, str) or reason not in ACTIONS:
        reason = "verification_failed" if status == "failed" and report.get("gate_failures") else STATUS_REASON.get(status)
    tips = []
    if reason:
        report["terminal_reason"] = reason
        action, evidence = ACTIONS[reason]
        report["next_action"] = {"action": action, "evidence": evidence}
        tips.append(action)
    if reason == "review_limit":
        if _count(result.get("review_round_limit")):
            report["review_round_limit"] = result["review_round_limit"]
        ticket = result.get("affected_ticket")
        if isinstance(ticket, str) and re.fullmatch(r"[0-9]{1,8}", ticket):
            report["affected_ticket"] = ticket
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


def summary(feature, result):
    report = _snapshot(feature, result)
    attempts = result.get("attempts")
    if isinstance(attempts, list):
        history = [_attempt(feature, item) for item in attempts if isinstance(item, dict)]
        report["attempts"] = history
        direct = [item for item in history if item.get("operation") != "drive"]
        totals = {key: sum(item[key] for item in direct if key in item)
                  for key in ("gate_failures", "agent_calls", "repair_attempts")
                  if any(key in item for item in direct)}
        if totals:
            report["direct_attempt_totals"] = totals
        commands = [item["agent_calls"] for item in history if "agent_calls" in item]
        if commands:
            report["run_agent_calls_total"] = sum(commands)
    return report


def drive_summary(top, feature, result):
    """Return the public snapshot for a drive outcome."""
    report = _snapshot(feature, _drive_outcome(result))
    return {key: report[key] for key in
            ("terminal_reason", "review_round_limit", "affected_ticket", "next_action", "feature_accepted")
            if key in report}


def _attempt(feature, result):
    report = _snapshot(feature, result)
    for key in ("schema", "feature", "recommendations", "next_action"):
        report.pop(key, None)
    return report


def _history(path, feature):
    if path.is_symlink() or not path.is_file():
        return []
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError, RecursionError):
        return []
    if not isinstance(report, dict) or report.get("feature") != feature or report.get("schema") != 1:
        return []
    attempts = report.get("attempts")
    return attempts if isinstance(attempts, list) else [report]


def record(top, feature, result, *, drive=False):
    """Preserve sanitized outcomes across runs without changing the execution result."""
    try:
        if not state.plain_feature(feature) or not feature.isprintable():
            return
        folder = Path(top) / state.STATE_DIR
        target = folder / "reports" / (feature + ".json")
        if any(p.is_symlink() for p in (folder.parent, folder, target.parent)):
            return
        data = _drive_data(folder, feature, result) if drive else result
        state.state_dir(top)
        with plan_lock.lock(top, "retro/" + feature):
            report = _snapshot(feature, data)
            history = _history(target, feature)
            report["attempts"] = history + [_attempt(feature, data)]
            drive_result.write_json(target, summary(feature, report))
    except Exception:
        print("feature-flow: retrospective unavailable", file=sys.stderr)


def annotate_drive(top, feature, result):
    """Attach wrapper effort to the wake already recorded by drive."""
    try:
        if not state.plain_feature(feature) or not feature.isprintable():
            return
        folder = Path(top) / state.STATE_DIR
        target = folder / "reports" / (feature + ".json")
        raw = drive_result.path(folder, feature)
        if any(path.is_symlink() for path in (folder.parent, folder, target.parent, target, raw)):
            return
        with plan_lock.lock(top, "retro/" + feature):
            if target.stat().st_mtime_ns < raw.stat().st_mtime_ns:
                return
            report = _read(folder, feature)
            if report.get("operation") != "drive" or not report.get("attempts"):
                return
            for key in ("requested_route", "agent_calls"):
                if key in result:
                    report[key] = result[key]
            for role, count in _snapshot(feature, result).get("consultations", {}).items():
                report.setdefault("consultations", {})[role] = report.get("consultations", {}).get(role, 0) + count
            report["attempts"][-1] = _attempt(feature, report)
            drive_result.write_json(target, summary(feature, report))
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
        data["attempts"] = _history(latest, feature) + [_attempt(feature, data)]
    return summary(feature, data)


def render(report, fmt):
    if fmt == "json":
        return json.dumps(report, indent=2, sort_keys=True)
    name = re.sub(r"[^A-Za-z0-9._ -]", "_", report["feature"])
    title = "Feature Flow retrospective — " + name
    lines = ["### " + title, "", "| Metric | Value |", "|---|---|"] if fmt == "markdown" else [title]
    for key, value in report.items():
        if key in ("schema", "feature", "recommendations", "attempts", "next_action"):
            continue
        if isinstance(value, dict):
            value = ", ".join("%s %s" % pair for pair in sorted(value.items())) or "none"
        label = key.replace("_", " ").capitalize()
        lines.append("| %s | %s |" % (label, value) if fmt == "markdown" else "%-24s %s" % (label, value))
    if report.get("attempts"):
        lines += ["", "Run attempts", ""]
        for number, attempt in enumerate(report["attempts"], 1):
            detail = [attempt["status"].replace("_", " ")]
            if attempt.get("route"):
                detail.append(attempt["route"])
            if attempt.get("terminal_reason"):
                detail.append(attempt["terminal_reason"].replace("_", " "))
            for field in ("gate_failures", "repair_attempts", "review_round_limit"):
                if field in attempt:
                    detail.append(field.replace("_", " ") + " " + str(attempt[field]))
            lines.append(f"{number}. " + " · ".join(detail))
    if report.get("next_action"):
        evidence = report["next_action"]["evidence"].replace("<feature>", name)
        if fmt == "markdown" and evidence.startswith(".feature-flow/"):
            path, space, remainder = report["next_action"]["evidence"].partition(" ")
            evidence = "`" + path.replace("<feature>", name) + "`" + space + remainder
        lines += ["", "Evidence location", "", evidence]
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
