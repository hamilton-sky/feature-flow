"""Sanitized metrics derived from the conductor's append-only event log."""

from collections import Counter
import hashlib
import re

from feature_flow.commands import evaluate
from feature_flow.infra import git, state


STORY_EVENTS = {"STORY-CLAIM": "claims", "STORY-RESUME": "resumes", "TICKET-CLAIM": "attempts",
                "TICKET-INTERRUPTED": "interruptions", "TICKET-REJECT": "rejections",
                "TICKET-VERIFIED": "verifications", "STORY-TEST-FALLBACK": "full_test_fallbacks",
                "STORY-FAIL": "review_failures", "STORY-DONE": "completions"}


def _story_counts(rows):
    counts = {}
    for _, _, event, detail in rows:
        if event in STORY_EVENTS:
            name = detail.partition(" ")[0]
            counts.setdefault(name, Counter())[STORY_EVENTS[event]] += 1
    return counts


def event_evidence(folder, feature):
    path = state.log_path(folder, feature)
    safe = not any(item.is_symlink() for item in (folder.parent, folder, path))
    content = path.read_bytes() if safe and path.is_file() else b""
    rows = evaluate.timed(content.decode("utf-8"))
    return rows, {"event_cutoff": len(rows), "event_digest": hashlib.sha256(content).hexdigest()}


def evidence(folder, feature):
    _, metadata = event_evidence(folder, feature)
    revision = git.commit_sha("HEAD", cwd=folder.parents[1])
    if revision:
        metadata["revision"] = revision
    return metadata


OBSERVATION_EVENTS = {"WAIT", "TAKEOVER", "RESUME", "STORY-RESUME", "ROLE-ASSIGNED", "ROLE-RETURNED"}


def _role_counts(rows):
    proofs = {}
    returned = set()
    rejected = set()
    for _, _, event, detail in rows:
        if event not in ("ROLE-ASSIGNED", "ROLE-RETURNED"):
            continue
        key, _, disposition = detail.partition(" ")
        if not re.fullmatch(r"[0-9a-f]{64}", key):
            continue
        if event == "ROLE-ASSIGNED" and disposition in ("initial", "retry"):
            proofs.setdefault(key, disposition)
        elif key in proofs and disposition in ("received", "rejected"):
            returned.add(key)
            if disposition == "rejected":
                rejected.add(key)
    return ({"external_assignments": len(proofs), "external_returns": len(returned),
             "external_retries": sum(kind == "retry" for kind in proofs.values()),
             "external_rejections": len(rejected)} if proofs else {})


def metrics(rows, routes):
    data = {}
    data["consultation_requests"] = sum(event in ("CONSULT", "ASK", "ASK-USER", "ASK-HUMAN")
                                        for _, _, event, _ in rows)
    data["stops"] = sum(event == "STOP" for _, _, event, _ in rows)
    data["stories"] = _story_counts(rows)
    per, totals, human, _ = evaluate.run_summary(rows)
    events = [event for _, _, event, _ in rows]
    for event in events:
        if event.startswith("MODE-") and event[5:].lower() in routes:
            data["route"] = event[5:].lower()
    data.update({k: totals[k] for k in ("builds", "reviews", "catches")})
    data.update({k: human[k] for k in ("questions_to_user", "handoffs", "takeovers")})
    data["escalations"] = totals["mode_escalations"]
    data["gate_failures"] = sum(e == "GATE-FAIL" or e.endswith("-GATE-FAIL") or
                                e == "MERGE-GATE-FULL-FAIL" for e in events)
    data["quality_guard_failures"] = events.count("GUARD-FAIL")
    data["consultations"] = [e.split("-")[1].lower() for e in events if e.startswith("ASK-")
                             and e.endswith(("-GIVEN", "-USER"))]
    meaningful = [stamp for stamp, _, event, _ in rows if stamp is not None and event not in OBSERVATION_EVENTS]
    if meaningful:
        data["duration_seconds"] = int((max(meaningful) - min(meaningful)).total_seconds())
    data["review_failures"] = events.count("VERDICT-FAIL")
    data.update(_role_counts(rows))
    timing = evaluate.timing(rows, per)
    if timing and timing.get("gate_runs"):
        data["gate_seconds"] = timing["gate_runs"]["total_seconds"]
    return data
