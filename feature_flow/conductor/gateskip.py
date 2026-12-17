"""Reuse a full gate only at its clean execution commit. Any plan file can be a test input.
The key covers the commit, commands.md and the changed paths supplied to the gate.
"""

import hashlib
import json

from feature_flow.infra import git


def key(c, changed):
    """`<commit> <digest>` for the folder c works in, now."""
    folder = getattr(c, "folder", None)
    path = c.at(c.commands)
    text = path.read_text(encoding="utf-8", errors="surrogateescape") if path.is_file() else ""
    # None runs all path checks. An empty list runs none. Keep filename boundaries, even for newlines.
    inputs = ["v3", text, None if changed is None else sorted(changed)]
    if getattr(c, "all", {}).get("project_commands_sha"):
        inputs.append(c.get("base"))
    digest = hashlib.sha256(json.dumps(inputs, ensure_ascii=True).encode("ascii")).hexdigest()
    head = git.head(cwd=folder)
    return "%s %s" % (head, digest) if head else ""


def ignored_inputs(folder):
    """An ignored config or generated dependency may change without changing HEAD."""
    entries = git._git("ls-files", "--others", "--ignored", "--exclude-standard", "--directory", "-z",
                       "--", ".", ":(exclude).feature-flow/state", ":(exclude).feature-flow/lanes",
                       ":(exclude)**/__pycache__", cwd=folder).stdout.split("\0")
    return any(entry and entry != ".feature-flow/" for entry in entries)


def candidate(c, changed):
    """Check both before and after execution. A command may itself change the checkout."""
    folder = getattr(c, "folder", None)
    return "" if git.changes(cwd=folder) or ignored_inputs(folder) else key(c, changed)


def clear(c):
    c.st["gate_green"] = ""


def unchanged(c, candidate_key):
    """Require the original evidence too, so a build-only pass stays build-only."""
    if candidate_key and c.get("gate_green") == candidate_key:
        sha = candidate_key.split()[0]
        if c.get("gate_at") in ("full " + sha, "build " + sha):
            return sha
    return ""
