"""Sanitized metrics derived from the conductor's append-only event log."""

from collections import Counter
import hashlib
import re

from feature_flow.commands import log_summary
from feature_flow.infra import git, state


STORY_EVENTS = {"STORY-CLAIM": "claims", "STORY-RESUME": "resumes", "TICKET-CLAIM": "attempts",
                "TICKET-INTERRUPTED": "interruptions", "TICKET-REJECT": "rejections",
                "TICKET-VERIFIED": "verifications", "STORY-TEST-FALLBACK": "full_test_fallbacks",
                "STORY-FAIL": "review_failures", "STORY-DONE": "completions"}


def story_review_stop(detail):
    """(story, repair limit) for the conductor's exhausted story checkpoint message."""
    if isinstance(detail, str):
        match = re.match(r"^the checkpoint of .+? still fails after ([0-9]{1,6}) round\(s\): "
                         r"story review of ([a-z0-9-]{1,100})(?:[. ]|$)", detail)
        if match:
            return match[2], int(match[1])
    return None


def story_counts(rows):
    counts = {}
    exhausted = set()
    for _, _, event, detail in rows:
        if event in ("RESET", "STORY-CLAIM"):
            if event == "RESET":
                exhausted.clear()
            else:
                exhausted.discard(detail.partition(" ")[0])
        if event == "STOP" and (stop := story_review_stop(detail)):
            name, _ = stop
            if name not in exhausted:
                counts.setdefault(name, Counter())["review_failures"] += 1
                exhausted.add(name)
        if event in STORY_EVENTS:
            name = detail.partition(" ")[0]
            counts.setdefault(name, Counter())[STORY_EVENTS[event]] += 1
    return counts


def event_evidence(folder, feature):
    path = state.log_path(folder, feature)
    safe = not any(item.is_symlink() for item in (folder.parent, folder, path))
    content = path.read_bytes() if safe and path.is_file() else b""
    rows = log_summary.timed(content.decode("utf-8"))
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
        if event == "ROLE-ASSIGNED" and disposition in ("initial", "retry", "scout"):
            proofs.setdefault(key, disposition)
        elif key in proofs and disposition in ("received", "rejected"):
            returned.add(key)
            if disposition == "rejected":
                rejected.add(key)
    if not proofs:
        return {}
    scouts = {key for key, kind in proofs.items() if kind == "scout"}
    return {"external_assignments": len(proofs), "external_returns": len(returned),
            "external_retries": sum(kind == "retry" for kind in proofs.values()),
            "external_rejections": len(rejected), "external_scout_assignments": len(scouts),
            "external_scout_returns": len(scouts & returned)}


def metrics(rows, routes):
    data = {}
    data["consultation_requests"] = sum(event in ("CONSULT", "ASK", "ASK-USER", "ASK-HUMAN")
                                        for _, _, event, _ in rows)
    data["stops"] = 0
    data["stories"] = story_counts(rows)
    per, totals, human, _ = log_summary.run_summary(rows)
    events = [event for _, _, event, _ in rows]
    for event in events:
        if event.startswith("MODE-") and event[5:].lower() in routes:
            data["route"] = event[5:].lower()
    data.update({k: totals[k] for k in ("builds", "reviews", "catches")})
    data.update({k: human[k] for k in ("questions_to_user", "handoffs", "takeovers")})
    data["escalations"] = totals["mode_escalations"]
    data["gate_passes"] = events.count("GATE-PASS")
    data["gate_failures"] = sum(e == "GATE-FAIL" or e.endswith("-GATE-FAIL") or
                                e == "MERGE-GATE-FULL-FAIL" for e in events)
    data["quality_guard_failures"] = events.count("GUARD-FAIL")
    data["consultations"] = [e.split("-")[1].lower() for e in events if e.startswith("ASK-")
                             and e.endswith(("-GIVEN", "-USER"))]
    meaningful = []
    previous = None
    for stamp, ticket, event, detail in rows:
        if event in OBSERVATION_EVENTS:
            continue
        identity = (ticket, event, detail)
        if identity != previous or event not in ("DONE", "STOP"):
            if stamp is not None:
                meaningful.append(stamp)
            if event == "STOP":
                data["stops"] += 1
        previous = identity
    if meaningful:
        data["duration_seconds"] = int((max(meaningful) - min(meaningful)).total_seconds())
    failed_reviews = [detail for _, _, event, detail in rows if event == "VERDICT-FAIL"]
    review_ids = {detail for detail in failed_reviews if re.fullmatch(r"[0-9a-f]{64}", detail)}
    data["review_failures"] = len(review_ids) + sum(not re.fullmatch(r"[0-9a-f]{64}", detail)
                                                  for detail in failed_reviews)
    data.update(_role_counts(rows))
    timing = log_summary.timing(rows, per)
    if timing and timing.get("gate_runs"):
        data["gate_seconds"] = timing["gate_runs"]["total_seconds"]
    return data
