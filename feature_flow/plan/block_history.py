"""Read-only views of the recorded decisions from one feature run."""

from feature_flow.infra import consultations as journal


def consultations(top, feature):
    """Return recorded consultant questions and adjudicated advice in handoff order."""
    from feature_flow.plan.block_progress import evidence_path, load_snapshot

    evidence_path(top, feature)  # name errors are invocation errors
    try:
        run, integrity = load_snapshot(top, feature)
        if "consultations" in run and integrity != "matched_runner_manifest":
            raise ValueError("Consultation history requires the recorded runner manifest")
        records = journal.entries(run)
    except (OSError, ValueError, RuntimeError, RecursionError):
        return {"feature": feature, "status": "unknown", "entries": [],
                "reason": "Consultation evidence could not be verified."}
    return {"feature": feature, "status": "available" if integrity == "matched_runner_manifest" else "unavailable",
            "entries": records}


def replay(top, feature):
    """Read the saved attempts and revisions. A replay never invokes a block."""
    from feature_flow.plan.block_progress import collect

    progress = collect(top, feature)
    result = {"feature": feature, "status": progress["status"], "events": [],
              "next_action": progress.get("next_action")}
    if progress["status"] != "available":
        result["reason"] = progress.get("reason")
        return result
    events = []
    for revision in progress["revisions"]:
        events.append({**revision, "kind": "repair"})
    for check in progress["checks"]:
        for attempt in check["attempts"]:
            events.append({**attempt, "kind": "check", "step": check["id"], "check_id": check["check_id"],
                           "ticket": check.get("ticket"), "reason": check["reason"]})
    for route in progress.get("routes", []):
        events.append({"kind": "route", "route_kind": route["kind"],
                       **{key: route[key] for key in ("sequence", "step", "boundary", "ticket", "selected", "by", "reason")}})
    for change in progress.get("changes", []):
        events.append({"kind": "change",
                       **{key: change[key] for key in ("sequence", "digest", "class", "outcome", "by", "summary")}})
    events.sort(key=lambda event: event["sequence"])
    result.update(events=events, mode=progress["mode"], plan_revision=progress["plan_revision"],
                  flow_digest=progress["flow_digest"])
    return result
