"""Read the recorded block progress for operator views."""

import json
import os
import stat
from pathlib import Path

from feature_flow.infra import state
from feature_flow.infra.block_evidence import KEY, digest, read_progress, unique_object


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


def load_evidence(top, feature):
    """Read the exact state bytes named by the last runner manifest, when present."""
    top = Path(top)
    path = evidence_path(top, feature)
    for directory in (path.parent.parent, path.parent):
        try:
            if not stat.S_ISDIR(directory.lstat().st_mode):
                raise OSError("Run state directory is not a regular directory")
        except FileNotFoundError:
            return {}
    data = _read_regular(path)
    run = state.parse(data.decode("utf-8")) if data is not None else {}
    if data and not run:
        raise ValueError("Run state does not contain any entries")

    saved = _read_regular(state.file_path(path.parent, feature, "trust"))
    if saved is None:
        if KEY in run:
            raise ValueError("The runner manifest for the block evidence is missing")
        return run

    manifest = json.loads(saved, object_pairs_hook=unique_object)
    actual = digest(data) if data is not None else None
    if not isinstance(manifest, dict) or manifest.get(path.relative_to(top).as_posix()) != actual:
        raise ValueError("Run state differs from the last runner manifest")
    return run


def collect(top, feature, *, plan_folder=None):
    """Project saved evidence for the CLI and page, distinguishing missing and damaged records."""
    if not state.plain_feature(feature):
        raise ValueError("The feature must be a plain folder name.")
    empty = {"feature": feature, "checks": [], "revisions": []}
    try:
        run = load_evidence(top, feature)
        progress = read_progress(run)
    except (OSError, ValueError, RecursionError):
        return {
            **empty, "status": "unknown",
            "reason": "The saved run state or block evidence could not be verified.",
            "next_action": "Inspect the feature's run state and runner manifest before relying on any check result.",
        }
    if progress is not None:
        return {**progress, "feature": feature, "status": "available"}

    plan = Path(plan_folder) if plan_folder is not None else Path(top) / (os.environ.get("FLOW_DIR") or "plans") / feature
    if (plan / "flow.json").is_file():
        reason = "A flow definition exists. This run has no saved block evidence."
    elif run:
        reason = "The run state has no saved block evidence."
    else:
        reason = "There is no saved block evidence for this feature."
    return {**empty, "status": "unavailable", "reason": reason, "next_action": None}
