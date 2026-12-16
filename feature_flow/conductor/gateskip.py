"""Reuse a full gate only at its clean execution commit. Any plan file can be a test input.
The key covers the commit, commands.md and the changed paths supplied to the gate.
"""

import hashlib

from feature_flow.infra import git


def key(c, changed):
    """`<commit> <digest>` for the folder c works in, now."""
    folder = getattr(c, "folder", None)
    path = c.at(c.commands)
    text = path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""
    digest = hashlib.sha256(("v2\0" + text + "\n\0\n" + "\n".join(sorted(changed or ()))).encode("utf-8")).hexdigest()
    head = git.head(cwd=folder)
    return "%s %s" % (head, digest) if head else ""


def candidate(c, changed):
    """Check both before and after execution. A command may itself change the checkout."""
    return "" if git.changes(cwd=getattr(c, "folder", None)) else key(c, changed)


def clear(c):
    c.st["gate_green"] = ""


def unchanged(c, candidate_key):
    """Require the original evidence too, so a build-only pass stays build-only."""
    if candidate_key and c.get("gate_green") == candidate_key:
        sha = candidate_key.split()[0]
        if c.get("gate_at") in ("full " + sha, "build " + sha):
            return sha
    return ""
