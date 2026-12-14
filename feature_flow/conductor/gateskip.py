"""The unchanged-tree skip of the full gate: a full run that already passed at this commit, with the same
commands.md and the same changed-file set, on a clean tree, is not run again.

The run state keeps `gate_green` as `<commit> <digest>`; the digest is a sha256 of the commands.md text and the
sorted changed list the run was given. A quick run never touches it, a failed full run clears it, and a lane has
its own because `c.st` is the lane's view of the state."""

import hashlib

from feature_flow.infra import git


def key(c, changed):
    """`<commit> <digest>` for the folder c works in, now."""
    folder = getattr(c, "folder", None)
    path = c.at(c.commands)
    text = path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""
    digest = hashlib.sha256((text + "\n\0\n" + "\n".join(sorted(changed or ()))).encode("utf-8")).hexdigest()
    head = git.head(cwd=folder)
    return "%s %s" % (head, digest) if head else ""


def record(c, changed):
    """A full run just passed: remember the tree it passed at, but only a clean tree: a run that passed with an
    uncommitted or untracked change says nothing about the clean tree left when that change is discarded."""
    clean = not git.changes(cwd=getattr(c, "folder", None))
    c.st["gate_green"] = key(c, changed) if clean else ""


def clear(c):
    """A full run failed: nothing is known green."""
    c.st["gate_green"] = ""


def unchanged(c, changed):
    """True when the last green full run was at this very key and the tree is clean, untracked files included."""
    green = c.get("gate_green", "")
    return bool(green) and green == key(c, changed) and not git.changes(cwd=getattr(c, "folder", None))
