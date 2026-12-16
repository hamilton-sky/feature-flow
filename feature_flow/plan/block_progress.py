"""Read the recorded block progress for operator views."""

import json
import os
import re
import stat
from pathlib import Path

from feature_flow.infra import state
from feature_flow.infra.block_evidence import KEY, digest, read_progress, reject_constant, unique_object

_PHASES = {
    "build": ("builder", "in_progress", "The build has been handed to the builder.",
              "Finish the build and advance the conductor."),
    "test": ("tester", "in_progress", "The acceptance tests have been handed to the tester.",
             "Finish the tester's task and advance the conductor."),
    "review": ("reviewer", "waiting_for_review", "The ticket is awaiting its review.",
               "Record the review verdict and advance the conductor."),
    "final": ("feature reviewer", "waiting_for_review", "The feature is awaiting its final review.",
              "Record the review verdict and advance the conductor."),
    "ask": ("consultant", "waiting_for_consultant", "The ticket is awaiting a consultant's answer.",
            "Record the consultant's answer and advance the conductor."),
    "merge": ("conductor", "waiting_for_merge", "The lane is awaiting a merge.",
              "Advance the conductor to merge the lane."),
}
_LANE_PHASE = re.compile(r"L([1-9][0-9]{0,2})\.phase")
_ASK_ROLES = {"architect", "designer", "po", "tester", "reviewer"}
_REVIEW_PASSES = {"spec", "quality", "single", "pair"}


def evidence_path(top, feature):
    """Locate the feature's run state without creating a state directory."""
    if not state.plain_feature(feature):
        raise ValueError("The feature must be a plain folder name.")
    return state.state_path(Path(top) / state.STATE_DIR, feature)


def _read_regular(path):
    try:
        if not stat.S_ISREG(path.lstat().st_mode):
            raise OSError("Run record is not a regular file")
        handle = os.open(path, os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
                         | getattr(os, "O_NONBLOCK", 0))
    except FileNotFoundError:
        return None
    with os.fdopen(handle, "rb") as record:
        if not stat.S_ISREG(os.fstat(record.fileno()).st_mode):
            raise OSError("Run record is not a regular file")
        return record.read()


def load_snapshot(top, feature):
    """Return (saved state, integrity) after checking the last runner manifest, when present."""
    top = Path(top)
    path = evidence_path(top, feature)
    for directory in (path.parent.parent, path.parent):
        try:
            if not stat.S_ISDIR(directory.lstat().st_mode):
                raise OSError("Run state directory is not a regular directory")
        except FileNotFoundError:
            return {}, "unavailable"
    data = _read_regular(path)
    run = state.parse(data.decode("utf-8")) if data is not None else {}
    if data and not run:
        raise ValueError("Run state does not contain any entries")

    saved = _read_regular(state.file_path(path.parent, feature, "trust"))
    if saved is None:
        if KEY in run or "specialty_handoffs" in run:
            raise ValueError("The runner manifest for the block evidence is missing")
        return run, "unverified" if data is not None else "unavailable"

    manifest = json.loads(saved, object_pairs_hook=unique_object, parse_constant=reject_constant)
    actual = digest(data) if data is not None else None
    if not isinstance(manifest, dict) or manifest.get(path.relative_to(top).as_posix()) != actual:
        raise ValueError("Run state differs from the last runner manifest")
    return run, "matched_runner_manifest"


def _active_conductor(run):
    lanes = sorted(int(match[1]) for key in run if (match := _LANE_PHASE.fullmatch(key)))
    active = []
    for lane in [None, *lanes]:
        prefix = "" if lane is None else f"L{lane}."
        phase = run.get(prefix + "phase")
        if phase not in _PHASES:
            continue
        role, status, reason, next_action = _PHASES[phase]
        review_pass = run.get(prefix + "review_pass")
        verdict = run.get(prefix + "verdict")
        if phase == "review" and review_pass in _REVIEW_PASSES:
            role = f"{review_pass} reviewer"
        if phase == "ask" and run.get(prefix + "ask_role") in _ASK_ROLES:
            role = run[prefix + "ask_role"]
        if (phase in ("review", "final") and verdict and verdict != "none") or (phase == "ask" and verdict in ("given", "user")):
            reason = "The reply has been recorded and is awaiting the conductor."
            status = "waiting_for_conductor"
            next_action = "Advance the conductor to process the recorded reply."
        if phase in ("review", "final") and verdict == "fail":
            status = "review_failed"
            reason = "The recorded review requested changes."
            next_action = "Check the findings and run status before continuing."
        if lane and phase == "review" and run.get(prefix + "review_blocked") == "1":
            status = "review_failed"
            reason = f"Lane {lane} reached its review limit. The ticket is isolated."
            next_action = "Inspect the saved lane findings and decide how to proceed."
        if run.get(prefix + "block_wait_user") == "1":
            role, status = "user", "waiting_for_human"
            reason = "The ticket has an open question for the user."
            next_action = "Answer under Consulted (user) in the ticket, commit the answer, and run next."
        ticket = run.get(prefix + "num", "")
        active.append(dict(phase=phase, role=role, status=status, reason=reason, next_action=next_action,
                           ticket=ticket if re.fullmatch(r"[0-9]+", ticket) else None, lane=lane))
    return active


def _specialty_handoffs(run):
    rows = json.loads(run.get("specialty_handoffs", "[]"), object_pairs_hook=unique_object)
    if not isinstance(rows, list):
        raise ValueError("Invalid specialty history")
    required = ("phase", "ticket", "role", "profile", "source", "reason", "plan_revision", "handoff", "prompt_sha256")
    for row in rows:
        if (not isinstance(row, dict) or set(row) - {*required, "lane", "outcome", "focus"}
                or not all(isinstance(row.get(key), str) for key in required)
                or type(row.get("lane")) is not int or row["lane"] < 0
                or not re.fullmatch("[0-9a-f]{64}", row["prompt_sha256"])):
            raise ValueError("Invalid specialty handoff")
        if "focus" in row and (not isinstance(row["focus"], list) or
                               not all(isinstance(topic, str) for topic in row["focus"])):
            raise ValueError("Invalid specialty focus")
        if "outcome" in row:
            result = row["outcome"]
            if (not isinstance(result, dict) or set(result) != {"status", "revision", "evidence"}
                    or not all(isinstance(value, str) for value in result.values())):
                raise ValueError("Invalid specialty result")
    return rows


def _command(feature, flag, ident):
    return "feature-flow blocks propose %s --%s %s" % (feature, flag, ident)


def _flow_view(progress, feature):
    """Version 2 evidence: its routes and changes, what waits, and the step the run is at. {} for version 1."""
    if progress["version"] != 2:
        return {}
    decisions = [{key: item[key] for key in ("step", "ticket", "kind", "by", "options", "default", "asked")
                  if key in item} for item in progress["pending"]]
    waiting = next((row for row in reversed(progress["changes"]) if row["outcome"] == "pending"), None)
    change = None if waiting is None else {
        "digest": waiting["digest"], "class": waiting["class"], "summary": waiting["summary"],
        "approve": _command(feature, "approve", waiting["digest"]),
        "discard": _command(feature, "discard", waiting["digest"])}
    routes = progress["routes"]
    step = decisions[0]["step"] if decisions else routes[-1]["step"] if routes else None
    view = {"routes": routes, "changes": progress["changes"], "pending": {"decisions": decisions, "change": change},
            "current_step": step}
    if decisions:
        view["next_action"] = "Answer the Block Flow decision %s and advance the conductor." % decisions[0]["step"]
    elif change:
        view["next_action"] = "Approve or discard the Block Flow change %s: %s or %s" % (
            change["digest"][:12], change["approve"], change["discard"])
    return view


def collect(top, feature, *, plan_folder=None):
    """Project saved evidence for the CLI and page, distinguishing missing and damaged records."""
    if not state.plain_feature(feature):
        raise ValueError("The feature must be a plain folder name.")
    empty = {"feature": feature, "checks": [], "revisions": [], "conductor": [], "specialty_handoffs": []}
    try:
        run, integrity = load_snapshot(top, feature)
        progress = read_progress(run)
        # Pending choices are rendered as lists in both views. A damaged row must never
        # produce a plausible status or prevent the operator from opening the page.
        if progress and progress["version"] == 2:
            for row in progress["pending"]:
                if (not all(isinstance(row.get(key), str) for key in ("step", "by", "kind", "default"))
                        or "ticket" not in row or not isinstance(row["ticket"], (str, type(None)))
                        or not isinstance(row.get("options"), list)
                        or not all(isinstance(option, str) for option in row["options"])):
                    raise ValueError("Invalid pending choice")
        handoffs = _specialty_handoffs(run)
    except (OSError, ValueError, RecursionError):
        return {
            **empty, "status": "unknown", "state_integrity": "unknown",
            "reason": "The saved run state or block evidence could not be verified.",
            "next_action": "Inspect the feature's run state and runner manifest before relying on any check result.",
        }
    conductor = _active_conductor(run)
    context = {"feature": feature, "state_integrity": integrity, "conductor": conductor,
               "specialty_handoffs": handoffs}
    human = next((item for item in conductor if item["status"] == "waiting_for_human"), None)
    failed = next((item for item in conductor if item["status"] == "review_failed"), None)
    next_action = (human or failed or (conductor[0] if conductor else {})).get("next_action")
    if progress is not None:
        if not human and (run.get("repair_sha") or not next_action or
                          any(check["status"] == "failed" for check in progress["checks"])):
            next_action = progress["next_action"]
        view = _flow_view(progress, feature)
        return {**progress, **context, **view, "status": "available",
                "next_action": view.get("next_action", next_action)}

    plan = Path(plan_folder) if plan_folder is not None else Path(top) / (os.environ.get("FLOW_DIR") or "plans") / feature
    if (plan / "flow.json").is_file():
        reason = "A flow definition exists. This run has no saved block evidence."
    elif run:
        reason = "The run state has no saved block evidence."
    else:
        reason = "There is no saved block evidence for this feature."
    return {**empty, **context, "status": "unavailable", "reason": reason, "next_action": next_action}
