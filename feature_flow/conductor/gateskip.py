"""Reuse a full gate only at its clean execution commit. Any plan file can be a test input.
The key covers the commit, commands.md and the changed paths supplied to the gate.
"""

import hashlib
import json
import os
import shlex
import shutil
import stat
import subprocess
import sys
from pathlib import Path

from feature_flow.infra import git, proc
from feature_flow.plan import commands
from feature_flow.verify import gate


def environment():
    """Verification commands inherit the environment. Hash its values without saving them."""
    transient = {"_", "OLDPWD", "SHLVL", "FLOW_SESSION", "FLOW_TAKEOVER", "FLOW_TRUST", "FLOW_TRUSTED",
                 "FLOW_TRUST_ACCEPT", "FLOW_TRUST_STEP", "FLOW_TRUST_STEP_STATE"}
    values = sorted((name, value) for name, value in os.environ.items()
                    if name not in transient)
    serialized = json.dumps([sys.executable, list(sys.version_info), values], ensure_ascii=True)
    return hashlib.sha256(serialized.encode("ascii")).hexdigest()


def key(c, changed, stamp=None):
    """`<commit> <digest>` for the folder c works in, now."""
    folder = getattr(c, "folder", None)
    path = c.at(c.commands)
    text = path.read_text(encoding="utf-8", errors="surrogateescape") if path.is_file() else ""
    # None runs all path checks. An empty list runs none. Keep filename boundaries, even for newlines.
    inputs = ["v4", text, None if changed is None else sorted(changed), stamp]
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
            ":(exclude,glob)**/__pycache__/**"]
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
            mode = stat.S_IMODE(info.st_mode).to_bytes(2, "big")
            digest.update(name + b"\0" + mode + hashlib.sha256(data).digest())
    except OSError:
        return None
    return digest.hexdigest() if names[0] else ""


def _external(folder, checks):
    """Hash named tools and any extra immutable inputs declared by the runner."""
    root = Path(folder or ".")
    fallback = "" if os.getenv("FLOW_UNATTENDED") == "1" else "[]"
    try:
        names = json.loads(os.getenv("FLOW_GATE_INPUTS", fallback))
        if not isinstance(names, list) or len(names) > 128 or any(not isinstance(n, str) or not n for n in names):
            return None
        files = {root / n for n in names}
        if any(checks):
            if sys.platform == "win32":
                shell = proc.windows_shell()
                if shell is None:
                    return None
                files.add(Path(shell))
            else:
                checks = ("bash", *checks)
        search_path = os.get_exec_path()
        for cmd in checks:
            if not cmd:
                continue
            lexer = shlex.shlex(cmd, posix=os.name != "nt", punctuation_chars=True)
            lexer.whitespace_split = True
            words = list(lexer)
            if not words or any(word and not word.strip("();<>|&") for word in words):
                return None
            tool = words[0].strip('"')
            if "/" in tool or "\\" in tool:
                files.add(root / tool)
            else:
                if any(not Path(entry).is_absolute() for entry in search_path):
                    return None
                found = shutil.which(tool)
                if not found or not Path(found).is_absolute():
                    return None
                files.add(Path(found))
        budget = 64 * 1024 * 1024
        digest = hashlib.sha256()
        for path in sorted(files):
            path = path.resolve(strict=True)
            info = path.stat()
            if not stat.S_ISREG(info.st_mode) or info.st_size > budget:
                return None
            digest.update(os.fsencode(path) + b"\0" + str(info.st_mode).encode() + b"\0")
            content = hashlib.sha256()
            with path.open("rb") as stream:
                for chunk in iter(lambda: stream.read(131072), b""):
                    budget -= len(chunk)
                    if budget < 0:
                        return None
                    content.update(chunk)
            digest.update(content.digest())
        return digest.hexdigest()
    except (ValueError, RuntimeError, OSError):
        return None


def inputs(c, extra=()):
    doc = commands.optional(c.at(c.commands))
    checks = [doc.value(name) for name in gate.KEYS] + [cmd for _, cmd in doc.checks]
    stamp = _stamp(getattr(c, "folder", None), (*checks, *extra))
    if stamp and (getattr(c, "all", {}).get("test_evidence") == "required"
                  or doc.value("Test evidence").strip() == "required"):
        # A cached exit-only success cannot prove execution after a change in policy.
        return hashlib.sha256(("required:" + stamp).encode("ascii")).hexdigest()
    return stamp


def current(c):
    stamp = inputs(c)
    return stamp is not None and stamp == c.get("gate_inputs")


def _stamp(folder, checks=()):
    files = fingerprint(git.toplevel(cwd=folder))
    if files is None:
        return None
    external = _external(folder, checks)
    if external is None:
        return None
    data = [str(Path(folder or ".").resolve()), files, environment(), external]
    return hashlib.sha256(json.dumps(data, ensure_ascii=True).encode("ascii")).hexdigest()


def candidate(c, changed, *, extra=()):
    """A clean revision and an independent fingerprint for local inputs."""
    folder = getattr(c, "folder", None)
    if git.changes(cwd=folder):
        return "", None
    stamp = inputs(c, extra)
    return key(c, changed, stamp), stamp


def record(c, before, changed):
    """A fresh pass may be recorded even if its local inputs are too large to cache."""
    key_before, stamp = before
    if not key_before or candidate(c, changed) != before:
        return False
    c.st["gate_inputs"] = stamp or "uncached"
    return True


def unchanged(c, candidate_key):
    """Require the original evidence too, so a build-only pass stays build-only."""
    if candidate_key and c.get("gate_green") == candidate_key:
        sha = candidate_key.split()[0]
        if c.get("gate_at") in ("full " + sha, "build " + sha):
            return sha
    return ""
