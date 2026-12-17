"""Reuse a full gate only at its clean execution commit. Any plan file can be a test input.
The key covers the commit, commands.md and the changed paths supplied to the gate.
"""

import hashlib
import json
import os
import stat
import subprocess
from pathlib import Path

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


def fingerprint(folder):
    """Bound the cost of hashing ignored inputs. None means verify again, never reuse."""
    root = Path(folder or ".")
    args = ["git", "ls-files", "--others", "--ignored", "--exclude-standard", "-z",
            "--", ".", ":(exclude).feature-flow/state", ":(exclude).feature-flow/lanes",
            ":(exclude)**/__pycache__"]
    chunks = []
    count = 0
    try:
        with subprocess.Popen(args, cwd=root, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as listing:
            for chunk in iter(lambda: listing.stdout.read1(65536), b""):
                count += chunk.count(b"\0")
                if count > 512:
                    if listing.poll() is None:
                        listing.kill()
                    return None
                chunks.append(chunk)
            if listing.wait() != 0:
                return None
    except OSError:
        return None
    names = b"".join(chunks).split(b"\0")
    budget = 8 * 1024 * 1024
    digest = hashlib.sha256()
    try:
        for name in filter(None, names):
            path = root / os.fsdecode(name)
            info = path.lstat()
            if not stat.S_ISREG(info.st_mode) or info.st_size > budget:
                return None
            with path.open("rb") as stream:
                data = stream.read(budget + 1)
            budget -= len(data)
            if budget < 0:
                return None
            digest.update(name + b"\0" + hashlib.sha256(data).digest())
    except OSError:
        return None
    return digest.hexdigest() if names[0] else ""


def current(c):
    stamp = fingerprint(getattr(c, "folder", None))
    return stamp is not None and stamp == c.get("gate_inputs", "")


def candidate(c, changed):
    """A clean revision and an independent fingerprint for local inputs."""
    folder = getattr(c, "folder", None)
    if git.changes(cwd=folder):
        return "", None
    stamp = fingerprint(folder)
    base = key(c, changed)
    if stamp and base:
        base += ":" + stamp
    return base, stamp


def record(c, before, changed):
    """A fresh pass may be recorded even if its local inputs are too large to cache."""
    key_before, stamp = before
    if not key_before or candidate(c, changed) != before:
        return False
    if stamp is None or stamp:
        c.st["gate_inputs"] = stamp or "uncached"
    elif c.get("gate_inputs"):
        c.st["gate_inputs"] = ""
    return True


def clear(c):
    c.st["gate_green"] = ""


def unchanged(c, candidate_key):
    """Require the original evidence too, so a build-only pass stays build-only."""
    if candidate_key and c.get("gate_green") == candidate_key:
        sha = candidate_key.split()[0]
        if c.get("gate_at") in ("full " + sha, "build " + sha):
            return sha
    return ""
