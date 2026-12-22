"""Best-effort run metrics for CI. Export only known categories and counts, never free-form wake or agent text."""

import argparse
import importlib
from collections import Counter
from contextlib import contextmanager
from contextvars import ContextVar
import json
import os
import math
from pathlib import Path
import re
import sys

from skywrights.infra import redaction
from skywrights.commands import delivery, drive_result, model_metrics, retro_events
from skywrights.commands.retro_events import STORY_EVENTS, event_evidence
from skywrights.commands.retro_render import render
from skywrights.conductor import contract
from skywrights.conductor.policy import engineering
from skywrights.infra import git, plan_lock, state
from skywrights.plan import modes, tickets as plan_tickets

_WRAPPER = ContextVar("retro_wrapper", default=None)

ROUTES = ("auto", "quick", *modes.ORDER)
ROLES = ("architect", "designer", "po", "tester", "advisor", "user")
STATUSES = ("stale", "waiting", "completed", "failed", "blocked", "paused", "planning_required", "approval_required",
            "clarification_required", "escalation_required", "verification_required", "consultation_required")
WAKE = {"done": "completed", "ask-user": "clarification_required", "replan": "planning_required",
        "time": "paused", "limit": "paused", "handoff": "paused", "waiting": "waiting", "spawn": "paused"}
METRICS = ("duration_seconds", "tickets", "resolved", "agent_calls", "builds", "reviews", "gate_passes", "repair_attempts",
           "direct_agent_calls", "driver_agent_calls",
           "plan_repairs", "assumptions", "catches", "gate_failures", "quality_guard_failures", "gate_seconds", "escalations",
           "questions_to_user", "handoffs", "takeovers", "consultation_requests", "stops", "review_failures",
           "external_assignments", "external_returns", "external_retries", "external_rejections",
           "external_scout_assignments", "external_scout_returns")


ACTIONS = {
    "ticket_status_mismatch": ("Standalone ticket received submitted, expected resolved. Inspect the attempt note "
                               "before resuming one correction.", "Ticket attempt note and Git history"),
    "ticket_status_repeated": ("Standalone ticket repeated submitted instead of resolved. Stop and inspect the "
                               "ticket history.", "Ticket attempt note and Git history"),
    "ticket_status_blocked": ("Standalone ticket received submitted, expected resolved. Inspect the blocked "
                              "attempt before starting new work.", "Ticket attempt note and Git history"),
    "acceptance_startup": ("Check application startup, dependencies and timeouts before retrying acceptance.",
                           ".skywrights/state/acceptance-attempts/"),
    "acceptance_inconclusive": ("Inspect the private tester logs and fix the runner or the missing assertion evidence.",
                                ".skywrights/state/acceptance-attempts/"),
    "preflight_failed": ("Fix the project check or runner setup reported by preflight before restarting.",
                         "Local run result"),
    "coverage_failed": ("Correct the missing requirement-to-check links and rerun coverage validation.",
                        "Local run result"),
    "plan_review_failed": ("Revise the draft using the local plan-review findings, then request independent review again.",
                           ".skywrights/state/plan-review-<feature>.json"),
    "story_review_limit": ("Inspect the retained story findings and get an operator decision before any further repair.",
                           "skywrights doctor <feature>"),
    "review_limit": ("Inspect the last review findings, address the unresolved findings, then decide how to resume.",
                     ".skywrights/state/flow-<feature>.findings or the lane findings named by the driver handoff"),
    "verification_failed": ("Inspect the first failed check in the gate log and fix its cause before resuming.",
                            "Local gate log"),
    "review_reply_conflict": ("Inspect the retained review reply and resolve its findings before continuing.",
                              "skywrights doctor <feature>"),
    "plan_required": ("Inspect the run result for the planning blocker and prepare or revise the plan.",
                      "Local run result"),
    "approval_required": ("Review the current plan and project checks before supplying approval.",
                          "Local run result"),
    "clarification_required": ("Answer the pending question before continuing.", "Local run result or driver handoff"),
    "route_escalation": ("Review the work that exceeded the selected route before approving a deeper route.",
                         "Local run result or driver handoff"),
    "engineering_approval": ("Review the local engineering decision and approve the revised plan before a fresh run.", "skywrights doctor <feature>"),
    "engineering_prerequisite": ("Resolve the local engineering prerequisite before a fresh run.", "skywrights doctor <feature>"),
    "invalid_engineering_report": ("Preserve the work and inspect the agent reply. A blocked status needs one ask or block report with evidence.",
                                   "Local engineering reply and driver handoff"),
    "interrupted_builder": ("Inspect and preserve the unfinished work before resuming.", "skywrights doctor <feature>"),
    "dispatch_required": ("Dispatch the pending assignments and resume after saving each reply.", ".skywrights/state/spawn-<feature>.json"),
    "worker_pending": ("Wait for the active worker to return, then check the conductor again.", "skywrights doctor <feature>"),
    "stale_evidence": ("Inspect the current local run state for the next verified outcome.", "skywrights doctor <feature>"),
    "paused": ("Check the local result for the pause reason and resume when ready.", "Local run result or driver handoff"),
    "blocked": ("Inspect the local result for the blocker before retrying.", "Local run result or driver handoff"),
}
STATUS_REASON = {"planning_required": "plan_required", "approval_required": "approval_required",
                 "clarification_required": "clarification_required", "escalation_required": "route_escalation",
                 "paused": "paused", "waiting": "worker_pending", "blocked": "blocked", "failed": "blocked"}


def _review_limit(text):
    if not isinstance(text, str):
        return None
    return re.search(r"still fails the [^\n]*review[^\n]* after (\d+) round\(s\)"
                     r"|feature review of [^\n]* still fails after (\d+) round\(s\)"
                     r"|review failed (\d+) times|(?:max(?:imum)?[ -]review|review limit)[^\n]*?\d+/(\d+)",
                     text, re.IGNORECASE)


def _final_review_ticket(folder, feature, known):
    review = folder / ("flow-review-" + feature + ".txt")
    try:
        if any(path.is_symlink() for path in (folder.parent, folder, review)) or not review.is_file():
            return None
        findings = review.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return None
    verdict = contract.parse(findings, "reviewer", strict=True)
    if verdict.status != "fail" or contract.review_problem(findings):
        return None
    matches = re.findall(r"^[ 	]*[0-9]+\.[ 	]+(?:blocker|major)\b[^\n]*?\(ticket[ 	]+([0-9]{1,8})\)",
                         findings, re.IGNORECASE | re.MULTILINE)
    numbers = {int(number) for number in matches}
    affected = [number for number in known if int(number) in numbers]
    return affected[0] if len(affected) == 1 else None


def _drive_outcome(folder, feature, result):
    def items(key):
        value = result.get(key)
        return value if isinstance(value, list) else []

    tickets = [item for item in items("tickets") if isinstance(item, dict)]
    reason = result.get("reason")
    data = {"status": WAKE.get(reason, "blocked") if isinstance(reason, str) else "blocked",
            "operation": "drive", "tickets": len(tickets),
            "resolved": sum(t.get("status") in plan_tickets.DONE for t in tickets),
            "plan_repairs": len(items("repairs")), "assumptions": len(items("assumptions"))}
    if reason == "spawn":
        data["terminal_reason"] = "dispatch_required"
    wake_text = result.get("text")
    if reason in ("stop", "ask-user") and isinstance(wake_text, str) and wake_text.startswith(engineering.APPROVAL):
        data.update(status="approval_required", terminal_reason="engineering_approval")
    if reason == "stop":
        if isinstance(wake_text, str) and wake_text.startswith("Acceptance inconclusive:"):
            data["terminal_reason"] = "acceptance_inconclusive"
        if isinstance(wake_text, str) and wake_text.startswith("review reply has an invalid verdict"):
            data["terminal_reason"] = "review_reply_conflict"
        if isinstance(wake_text, str) and wake_text.startswith("the tester of ") and "did not finish after" in wake_text:
            data["terminal_reason"] = ("acceptance_startup" if "during application startup" in wake_text
                                       else "acceptance_inconclusive")
        if isinstance(wake_text, str) and wake_text.startswith(engineering.BLOCKED):
            data["terminal_reason"] = "engineering_prerequisite"
        if isinstance(wake_text, str) and wake_text.startswith(engineering.INVALID):
            data["terminal_reason"] = "invalid_engineering_report"
        if isinstance(wake_text, str) and wake_text.startswith(("unfinished story ticket ", "working tree is dirty after ")):
            data["terminal_reason"] = "interrupted_builder"
        story_stop = retro_events.story_review_stop(wake_text)
        if story_stop:
            data.update(terminal_reason="story_review_limit", review_scope="story",
                        affected_story=story_stop[0], review_round_limit=story_stop[1])
        match = _review_limit(wake_text)
        if match or (isinstance(wake_text, str) and "at its review limit" in wake_text):
            data["terminal_reason"] = "review_limit"
            prefix = re.match(r"(\d{1,8})-|lane \d+ blocked on ticket (\d{1,8})\b", wake_text)
            ticket = next((number for number in prefix.groups() if number), None) if prefix else None
            known = {number for item in tickets if isinstance(number := item.get("num"), str)
                     and re.fullmatch(r"[0-9]{1,8}", number)}
            if match and match.group(2):
                data["review_scope"] = "feature"
                ticket = _final_review_ticket(folder, feature, known)
            if ticket in known:
                data["affected_ticket"] = ticket
                # Older blocked snapshots can still contain the builder's resolved marker.
                if prefix and data.get("review_scope") != "feature":
                    data["resolved"] = sum(t.get("num") != ticket and t.get("status") in plan_tickets.DONE
                                           for t in tickets)
            if match:
                data["review_round_limit"] = int(next(part for part in match.groups() if part)[:12])
    return data


def _drive_data(folder, feature, result, current=None):
    data = _drive_outcome(folder, feature, result)
    data.update(model_policy=result.get("model_policy"), model_usage=result.get("model_usage"))
    if _count(result.get("driver_agent_calls")):
        data.update(agent_calls=result["driver_agent_calls"], driver_agent_calls=result["driver_agent_calls"])
    rows, metadata = event_evidence(folder, feature) if current is None else current
    data.update({key: result.get(key, value) for key, value in metadata.items()})
    data["revision"] = result.get("revision")
    if not rows or data["event_digest"] != metadata["event_digest"]:
        return data
    data.update(retro_events.metrics(rows, ROUTES))
    if result.get("reason") in ("handoff", "stop"):
        for _, ticket, event, _ in reversed(rows):
            if event in ("BUILD", "START", "STATUS-RETRY", "DONE", "RESET"):
                break
            if event in ("STATUS-MISMATCH", "STATUS-REPEATED"):
                reason = "ticket_status_mismatch" if result["reason"] == "handoff" else "ticket_status_blocked"
                data["terminal_reason"] = "ticket_status_repeated" if event == "STATUS-REPEATED" else reason
                data["affected_ticket"] = ticket
                break
    return data


def _count(value):
    return type(value) in (int, float) and 0 <= value <= 10**12 and math.isfinite(value)


def _snapshot(feature, result):
    status = result.get("status")
    status = status if status in STATUSES else "unknown"
    report = {"schema": 1, "feature": feature, "status": status}
    for key in ("revision", "event_digest"):
        value = result.get(key)
        if isinstance(value, str) and re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", value):
            report[key] = value
    if _count(result.get("event_cutoff")):
        report["event_cutoff"] = result["event_cutoff"]
    for key in ("requested_route", "route"):
        value = result.get(key, result.get("selected_route") if key == "route" else None)
        if value in ROUTES:
            report[key] = value
    if result.get("operation") in ("run", "resume", "drive", "conductor"):
        report["operation"] = result["operation"]
    if report.get("operation") in ("drive", "conductor"):
        report["feature_accepted"] = None if status == "stale" else status == "completed"
    if result.get("model_policy") in ("balanced", "economy", "quality"):
        report["model_policy"] = result["model_policy"]
    assignments = model_metrics.safe(result.get("model_usage"))
    if assignments:
        report["model_usage"] = assignments
    for key in METRICS:
        if _count(result.get(key)):
            report[key] = result[key]
    stories = result.get("stories")
    if isinstance(stories, dict):
        for name, counts in stories.items():
            if isinstance(name, str) and re.fullmatch("[a-z0-9-]{1,100}", name) and isinstance(counts, dict):
                safe = {k: counts[k] for k in STORY_EVENTS.values() if _count(counts.get(k))}
                if safe:
                    report.setdefault("stories", {})[name] = safe
    checks = result.get("verification", {})
    if isinstance(checks, dict):
        counts = {k: checks[k] for k in ("passed", "failed", "skipped", "inconclusive") if _count(checks.get(k))}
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
        if reason == "story_review_limit":
            story = result.get("affected_story")
            if isinstance(story, str) and re.fullmatch(r"[a-z0-9-]{1,100}", story):
                report.update(affected_story=story, review_scope="story", operator_decision_required=True)
        if reason == "review_limit" and result.get("review_scope") == "feature":
            report["review_scope"] = "feature"
            evidence = ".skywrights/state/flow-review-<feature>.txt"
        report["next_action"] = {"action": action, "evidence": evidence}
        tips.append(action)
    if reason in ("ticket_status_mismatch", "ticket_status_repeated", "ticket_status_blocked"):
        ticket = result.get("affected_ticket")
        if isinstance(ticket, str) and re.fullmatch(r"[0-9]{1,8}", ticket):
            report["affected_ticket"] = ticket
    if reason in ("review_limit", "story_review_limit"):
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
        direct = [item for item in history if item.get("operation") in ("run", "resume")]
        totals = {key: sum(item[key] for item in direct if key in item)
                  for key in ("gate_failures", "agent_calls", "repair_attempts")
                  if any(key in item for item in direct)}
        if totals:
            report["direct_attempt_totals"] = totals
        commands = [item["agent_calls"] for item in history if "agent_calls" in item]
        if commands:
            report["run_agent_calls_total"] = sum(commands)
        for key in ("direct_agent_calls", "driver_agent_calls"):
            counts = [item[key] for item in history if key in item]
            if counts:
                report[key + "_total"] = sum(counts)
    return report


def drive_summary(top, feature, result):
    """Return the public snapshot for a drive outcome."""
    if not isinstance(result, dict) or not isinstance(result.get("reason"), str):
        return {}
    if not state.plain_feature(feature) or not feature.isprintable():
        return {}
    report = _snapshot(feature, _drive_data(Path(top) / state.STATE_DIR, feature, result))
    if action := report.get("next_action"):
        action["evidence"] = action["evidence"].replace("<feature>", feature)
    return {key: report[key] for key in
            ("terminal_reason", "review_round_limit", "affected_ticket", "affected_story",
             "operator_decision_required", "next_action", "feature_accepted",
             "reviews", "review_failures", "gate_passes", "gate_failures", "resolved", "stops", "driver_agent_calls")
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


def wrapped():
    return bool((_WRAPPER.get() or {}).get("delivery_id"))


@contextmanager
def wrapper(result):
    """Carry run metrics into this invocation's driver snapshot."""
    token = _WRAPPER.set(result)
    try:
        yield
    finally:
        _WRAPPER.reset(token)


def _with_wrapper(feature, data, outer):
    report = _snapshot(feature, data)
    extra = _snapshot(feature, outer)
    if "requested_route" in extra:
        report["requested_route"] = extra["requested_route"]
    direct = extra.get("direct_agent_calls", extra.get("agent_calls"))
    if direct is not None:
        report["direct_agent_calls"] = direct
        report["agent_calls"] = direct + report.get("driver_agent_calls", 0)
    if extra.get("model_usage"):
        report["model_usage"] = extra["model_usage"]
    for role, count in extra.get("consultations", {}).items():
        roles = report.setdefault("consultations", {})
        roles[role] = roles.get(role, 0) + count
    return report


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
        outer = _WRAPPER.get()
        if drive and outer is not None:
            data = _with_wrapper(feature, data, outer)
        state.state_dir(top)
        with plan_lock.lock(top, "retro/" + feature):
            report = _snapshot(feature, data)
            history = _history(target, feature)
            if drive and history and "event_cutoff" in history[-1]:
                rows, metadata = event_evidence(folder, feature)
                if metadata["event_digest"] == report.get("event_digest"):
                    # The new driver attempt accounts for its own terminal event.
                    rows_before_wake = rows[:-1] if rows and _event_outcome(rows[-1], report.get("revision")).get(
                        "reason") == result.get("reason") else rows
                    history += _manual_attempts(folder, feature, rows_before_wake, history[-1]["event_cutoff"])
            report["attempts"] = history + [_attempt(feature, data)]
            snapshot = summary(feature, report)
            if result.get("delivery_id") and result.get("attempt"):
                snapshot.update(delivery_id=result["delivery_id"], attempt=result["attempt"])
            drive_result.write_json(target, redaction.public(snapshot))
    except Exception:
        print("skywrights: retrospective unavailable", file=sys.stderr)


def _event_outcome(last, revision, *, historical=False):
    _, _, event, detail = last
    if event == "STOP":
        return {"reason": "stop", "text": detail}
    if (event == "DONE" and re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", detail)
            and (historical or detail == revision)):
        return {"reason": "done"}
    if event == "WAIT":
        return {"reason": "waiting"}
    if event == "HANDOFF":
        return {"reason": "handoff"}
    return {}


def _manual_attempts(folder, feature, rows, cutoff):
    cutoff = int(cutoff)
    start = cutoff
    history = []
    previous = None
    for index, row in enumerate(rows[cutoff:], cutoff):
        _, ticket, event, detail = row
        if event not in ("STOP", "RESET", "HANDOFF", "DONE"):
            continue
        if index == start and previous == (ticket, event, detail):
            start = index + 1
            continue
        outcome = _event_outcome(row, None, historical=True)
        data = _drive_outcome(folder, feature, outcome)
        data.update(retro_events.metrics(rows[start:index + 1], ROUTES))
        data.update(operation="conductor", event_cutoff=index + 1)
        if event == "RESET" or not outcome:
            data.update(status="stale", terminal_reason="stale_evidence")
        for key in ("tickets", "resolved", "plan_repairs", "assumptions"):
            data.pop(key, None)
        history.append(_attempt(feature, data))
        previous = (ticket, event, detail)
        start = index + 1
    return history


def _current_drive(folder, feature, source=None, snapshot=None):
    rows, metadata = event_evidence(folder, feature)
    if snapshot is None and not rows:
        raise ValueError
    top = folder.parents[1]
    revision = git.commit_sha("HEAD", cwd=top)
    log = state.log_path(folder, feature)
    saved = snapshot or {}
    cutoff = saved.get("event_cutoff", 0)
    advanced = (snapshot is None or
                (saved["event_digest"] != metadata["event_digest"] if "event_digest" in saved
                 else log.is_file() and log.stat().st_mtime_ns > source.stat().st_mtime_ns))
    drifted = saved.get("revision") is not None and saved["revision"] != revision
    dirty_completion = bool(saved.get("revision") and saved.get("feature_accepted")
                            and not git.is_clean(cwd=top))
    if not advanced and not drifted and not dirty_completion:
        return saved
    rows_for_status = [row for row in rows[int(cutoff):] if row[2] not in ("ROLE-ASSIGNED", "ROLE-RETURNED")]
    result = {"tickets": drive_result.ticket_list(top, feature, os.environ), "revision": revision}
    if advanced and rows_for_status and len(rows) > cutoff:
        outcome = _event_outcome(rows_for_status[-1], revision)
        if outcome.get("reason") != "done" or git.is_clean(cwd=top):
            result.update(outcome)
    data = _drive_data(folder, feature, result, current=(rows, metadata))
    if snapshot is None:
        data["operation"] = "conductor"
    for key in ("plan_repairs", "assumptions"):
        data.pop(key, None)
    if "reason" not in result:
        data.update(status="stale", terminal_reason="stale_evidence")
    if event_evidence(folder, feature)[1] != metadata or git.commit_sha("HEAD", cwd=top) != revision:
        data = {**data, "status": "stale", "terminal_reason": "stale_evidence"}
    history = saved.get("attempts", [saved] if saved else [])
    data["attempts"] = history + _manual_attempts(folder, feature, rows, cutoff)
    return summary(feature, data)


def _read(folder, feature):
    latest = folder / "reports" / (feature + ".json")
    old = drive_result.path(folder, feature)
    if any(p.is_symlink() for p in (folder.parent, folder, latest.parent)):
        raise ValueError
    top = folder.parents[1]
    saved = delivery.read(top, feature)
    attempt = saved.get("latest", {}) if saved else {}
    source = latest
    if old.is_file() and (not latest.is_file() or old.stat().st_mtime_ns > latest.stat().st_mtime_ns):
        source = old
    if source.is_symlink():
        raise ValueError
    if not source.is_file():
        if attempt.get("strategy") == "direct":
            revision = attempt["outcome"]["revision"]
            snapshot = summary(feature, dict(attempt, revision=revision, status=attempt["outcome"]["status"]))
            return _delivery_outcome(top, feature, snapshot, attempt, saved)
        return _delivery_outcome(top, feature, _current_drive(folder, feature), attempt, saved)
    try:
        data = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return _delivery_outcome(top, feature, _current_drive(folder, feature), attempt, saved)
    if not isinstance(data, dict) or data.get("feature") != feature or data.get("schema") != 1:
        return _delivery_outcome(top, feature, _current_drive(folder, feature), attempt, saved)
    recorded_id, recorded_attempt = data.get("delivery_id"), data.get("attempt")
    if source == old:
        rows, metadata = event_evidence(folder, feature)
        captured = {key: data[key] for key in metadata if key in data}
        recorded = _drive_data(folder, feature, data, current=(rows, metadata))
        log = state.log_path(folder, feature)
        if not captured and log.is_file() and log.stat().st_mtime_ns > source.stat().st_mtime_ns:
            for key in metadata:
                recorded.pop(key, None)
        recorded.update(captured)
        data = recorded
        data["attempts"] = _history(latest, feature) + [_attempt(feature, data)]
    snapshot = summary(feature, data)
    is_drive = snapshot.get("operation") == "drive"
    log = state.log_path(folder, feature)
    native_later = (log.is_file() and not log.is_symlink() and log.stat().st_mtime_ns > source.stat().st_mtime_ns)
    if is_drive or native_later:
        snapshot = _current_drive(folder, feature, source, snapshot)
    if recorded_id and snapshot.get("status") == "completed" and (
            not saved or recorded_id != saved["delivery_id"] or recorded_attempt != attempt.get("attempt")):
        snapshot.update(status="stale", terminal_reason="stale_evidence", feature_accepted=None)
    return _delivery_outcome(top, feature, snapshot, attempt, saved)


def _delivery_outcome(top, feature, snapshot, attempt, saved):
    outcome = attempt.get("outcome", {})
    current = git.commit_sha("HEAD", cwd=top)
    folder = top / state.STATE_DIR
    managed = bool((saved or {}).get("approvals") or (folder / ("layout-" + feature + ".json")).exists()
                   or state.load(state.state_path(folder, feature)).get("approved_inputs"))
    if ((managed and snapshot.get("status") == "completed") or outcome.get("delivery_accepted")
            or outcome.get("scoped_success")):
        try:
            if (snapshot.get("revision") != current or snapshot.get("event_digest") != attempt.get("event_digest")
                    or not delivery.current_success(top, feature, saved)):
                raise ValueError
        except (ValueError, OSError, RuntimeError, KeyError, TypeError):
            snapshot.update(status="stale", terminal_reason="stale_evidence", feature_accepted=None)
    if (outcome and snapshot.get("status") != "stale"
            and snapshot.get("revision") == outcome.get("revision") == current
            and attempt.get("event_digest") == snapshot.get("event_digest")):
        snapshot.update(status=outcome["status"], outcome=outcome,
                        delivery_id=saved["delivery_id"], attempt=attempt["attempt"])
        if outcome.get("review") == "blocked" and state.load(state.state_path(folder, feature)).get("pending_fix"):
            snapshot["next_action"] = dict(owner="maintainer", evidence="review-history/" + feature,
                                           action="Review the findings and preview a repair ticket with --amend.")
        if outcome.get("delivery_accepted") is not None:
            snapshot["feature_accepted"] = outcome["delivery_accepted"]
            snapshot.update({k: attempt[k] for k in ("delivery_base", "approved_scope", "approval_digest")
                             if k in attempt})
    elif snapshot.get("operation") == "drive" and snapshot.get("status") == "completed":
        binding = top / state.STATE_DIR / ("layout-" + feature + ".json")
        if binding.is_file() and (binding.is_symlink() or
                                  "execution_policy" in json.loads(binding.read_text(encoding="utf-8"))):
            snapshot.update(status="stale", terminal_reason="stale_evidence", feature_accepted=None)
    return snapshot


MODES = ("report", "eval", "usage", "models")


def parser():
    parser = argparse.ArgumentParser(prog="skywrights retro")
    parser.add_argument("feature", nargs="?")
    parser.add_argument("more", nargs="*", help="with --usage: ROLE TOKENS [MODEL], to record a subagent's tokens")
    parser.add_argument("--format", choices=("json", "markdown", "terminal"), help="the retrospective's format")
    parser.add_argument("--strict", action="store_true", help="fail when the current outcome cannot be verified")
    parser.add_argument("--report", action="store_true", help="what the run did, from its log, then plan vs reality")
    parser.add_argument("--eval", action="store_true", help="record the run in plans/<feature>/eval.json, with your verdict")
    parser.add_argument("--later", action="store_true", help="with --eval: also the fixes and reverts since the run")
    parser.add_argument("--out", help="with --eval: the folder for eval.json (default plans/<feature>)")
    parser.add_argument("--claude-home", help="with --eval: the Claude Code folder to read transcripts from")
    parser.add_argument("--compare", nargs="+", help="with --eval: earlier eval.json files to compare with")
    parser.add_argument("--usage", action="store_true", help="the tokens the run recorded, by role, model and ticket")
    parser.add_argument("--models", action="store_true", help="preview the role assignments without launching agents")
    parser.add_argument("--launcher", choices=("claude", "codex", "subagent"), help="with --models")
    parser.add_argument("--role", help="with --models: one role")
    return parser


OWN = {"eval": ("later", "out", "claude_home", "compare"), "models": ("launcher", "role"), "usage": ("more",)}


def other(args, parse, front):
    """Run the folded-in view the options name (report, eval, usage or models) and return its exit code; None when no
    such option is set."""
    chosen = [name for name in MODES if getattr(args, name)]
    if len(chosen) > 1 or (chosen and (args.strict or args.format)):
        parse.error("--%s stands alone: it takes no other view, --strict or --format" % chosen[0])
    mode = chosen[0] if chosen else None
    for name, fields in OWN.items():
        for field in fields:
            if getattr(args, field) and mode != name:
                parse.error("%s goes with --%s" % ("extra arguments" if field == "more" else "--" + field.replace("_", "-"), name))
    if mode is None:
        return None
    feature = args.feature
    if mode == "models":
        if feature and not state.plain_feature(feature):
            parse.error("invalid feature name")
        from skywrights.commands import model_policy
        return model_policy.main(([feature] if feature else []) + (["--launcher", args.launcher] if args.launcher else [])
                                 + (["--role", args.role] if args.role else []))
    if not feature:
        parse.error("--%s needs a feature" % mode)
    if mode == "report":
        from skywrights.commands import log_summary
        return log_summary.main([feature])
    if mode == "usage":
        from skywrights.infra import usage
        return usage.main([feature] + args.more, git.toplevel() or Path.cwd())
    evaluate = front("skywrights.commands.evaluate")
    return evaluate.main([feature] + (["--later"] if args.later else []) + (["--out", args.out] if args.out else [])
                         + (["--claude-home", args.claude_home] if args.claude_home else [])
                         + (["--compare"] + args.compare if args.compare else []))


def main(argv, front=importlib.import_module):
    """The retrospective of a run (CI's), or with --report, --eval, --usage or --models one of the views folded in.
    front imports the optional evaluate module; skywrights.command passes the one that ends a missing module with a
    message."""
    parse = parser()
    args = parse.parse_args(argv)
    done = other(args, parse, front)
    if done is not None:
        return done
    args.format = args.format or "terminal"
    folder = Path.cwd() / state.STATE_DIR
    try:
        feature = args.feature
        if feature is None:
            files = list((folder / "reports").glob("*.json")) + list(folder.glob("result-*.json"))
            files.extend(folder.glob("flow-*.log"))
            recent = max((path for path in files if path.is_file() and not path.is_symlink()),
                         key=lambda p: p.stat().st_mtime_ns)
            if recent.parent != folder:
                feature = recent.stem
            else:
                feature = recent.stem[len("flow-" if recent.suffix == ".log" else "result-"):]
        if not state.plain_feature(feature) or not feature.isprintable():
            parse.error("expected a plain feature name")
        report = _read(folder, feature)
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8")  # the markdown title holds non-ASCII text a Windows code page cannot print
        print(render(report, args.format))
        missing_log = report.get("operation") in ("drive", "conductor") and not report.get("event_cutoff")
        if args.strict and (report["status"] in ("stale", "unknown") or missing_log):
            print("skywrights: current retrospective evidence is stale or incomplete", file=sys.stderr)
            return 2
    except (OSError, ValueError, TypeError, AttributeError, KeyError, RecursionError):
        print("skywrights: no readable retrospective available", file=sys.stderr)
        if args.format == "json":
            print("null")
        return 2 if args.strict else 0
    return 0
