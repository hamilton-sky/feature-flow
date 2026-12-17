"""Bind a live-page approval to the reviewed draft and the result of applying its choices."""
import hashlib
import json
from pathlib import Path

from feature_flow.infra import state


STALE = "the draft changed since review. Refresh the page and approve the revised Plan before continuing"


def digest(folder, feature, changes=None):
    """Fingerprint every file the planner will copy, optionally with pending pick writes overlaid."""
    changes = changes or {}
    files = {}
    for path in folder.rglob("*"):
        if path.is_symlink():
            raise ValueError("cannot approve a live draft with a symlink: %s" % path)
        if path.is_file() and path not in changes:
            files[path] = hashlib.sha256(path.read_bytes()).hexdigest()
    files.update({path: hashlib.sha256(data).hexdigest() for path, data in changes.items()})
    entries = sorted((path.relative_to(folder).as_posix(), value) for path, value in files.items())
    shared = Path(".feature-flow/commands.md")
    if folder / "commands.md" not in files and shared.is_file():
        if shared.is_symlink() or shared.parent.is_symlink():
            raise ValueError("project commands must be a regular file")
        entries.append(("../.feature-flow/commands.md", hashlib.sha256(shared.read_bytes()).hexdigest()))
    return hashlib.sha256(json.dumps([feature, entries]).encode()).hexdigest()


def review_digest(folder, feature, revision, published, tickets):
    """Bind a CLI review to the draft content, revision and approved plan layout."""
    key = "\0".join((revision, digest(folder, feature), published, tickets))
    return hashlib.sha256(key.encode()).hexdigest()


def receipt(draft):
    return Path(draft).parent.parent / ("live-approval-%s.state" % draft.name)


def _key(approval):
    return hashlib.sha256(json.dumps(approval, sort_keys=True).encode()).hexdigest()


def applied(draft, approval, current):
    saved = state.load(receipt(draft))
    return bool(saved and saved.get("approval") == _key(approval) and saved.get("result") == current)


def apply(draft, approval, writes):
    """Called under the plan lock. A partial write must never be acceptable."""
    if digest(draft, draft.name) != approval["digest"]:
        raise ValueError(STALE)
    expected = digest(draft, draft.name, writes)
    state.save(receipt(draft), {"approval": _key(approval), "result": expected})
    for path, data in writes.items():
        path.write_bytes(data)
    check(draft)


def check(draft, copy=None):
    """Only live approvals have a receipt. A chat approval still follows the ordinary checks."""
    path = receipt(draft)
    if path.exists() and state.load(path).get("result") != digest(copy or draft, draft.name):
        raise ValueError(STALE)
