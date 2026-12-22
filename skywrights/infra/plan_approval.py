"""Fingerprints of a draft plan: the digest an approval and a stale-write check compare."""
import hashlib
import json
from pathlib import Path

STALE = "the draft changed since it was read. Read it again and redo the change"


def digest(folder, feature):
    """Fingerprint every file the planner will copy."""
    files = {}
    for path in folder.rglob("*"):
        if path.is_symlink():
            raise ValueError("cannot approve a draft with a symlink: %s" % path)
        if path.is_file():
            files[path] = hashlib.sha256(path.read_bytes()).hexdigest()
    entries = sorted((path.relative_to(folder).as_posix(), value) for path, value in files.items())
    shared = Path(".skywrights/commands.md")
    if folder / "commands.md" not in files and shared.is_file():
        if shared.is_symlink() or shared.parent.is_symlink():
            raise ValueError("project commands must be a regular file")
        entries.append(("../.skywrights/commands.md", hashlib.sha256(shared.read_bytes()).hexdigest()))
    return hashlib.sha256(json.dumps([feature, entries]).encode()).hexdigest()


def review_digest(folder, feature, revision, published, tickets):
    """Bind a CLI review to the draft content, revision and approved plan layout."""
    key = "\0".join((revision, digest(folder, feature), published, tickets))
    return hashlib.sha256(key.encode()).hexdigest()
