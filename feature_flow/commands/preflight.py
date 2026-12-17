"""Project-owned readiness checks and requirement traceability for the run entry point."""

import os
from pathlib import Path
import re
import shutil

from feature_flow.commands import launch
from feature_flow.commands.decisions import Stop
from feature_flow.infra import git
from feature_flow.plan import commands
from feature_flow.verify import checks, direct


def requirements(text):
    items = {}
    for line in text.splitlines():
        if not line.startswith("Requirement:"):
            continue
        fields = line[len("Requirement:"):].split(maxsplit=1)
        if len(fields) != 2 or not re.fullmatch(r"[\w.-]+", fields[0]) or not fields[1].strip():
            raise Stop("blocked", "expected Requirement: <id> <observable behavior>")
        key, behavior = fields
        if key in items:
            raise Stop("blocked", "duplicate requirement ID: " + key)
        items[key] = behavior.strip()
    return items


def coverage(top, folder, doc, task, result):
    """Only declared requirements can be compared mechanically. IDs alone never prove behavior."""
    result["coverage"] = "failed"
    source = requirements(task or "")
    name = doc.value("Requirements").strip()
    if name:
        path = top / name
        if (Path(name).is_absolute() or ".." in Path(name).parts or path.resolve() != path or not path.is_file()
                or git.show_text("HEAD:" + path.relative_to(top).as_posix(), top) != path.read_text(encoding="utf-8")):
            raise Stop("blocked", "Requirements must name a committed repository file")
        declared = requirements(path.read_text(encoding="utf-8"))
        if not declared:
            raise Stop("blocked", "no Requirement: lines in " + name)
        for key, value in declared.items():
            if key in source and source[key] != value:
                raise Stop("blocked", "conflicting requirement: " + key)
            source[key] = value
    spec = folder / "spec.md"
    planned = requirements(spec.read_text(encoding="utf-8")) if spec.is_file() else {}
    changed = sorted(key for key, value in source.items() if planned.get(key) != value)
    if changed:
        raise Stop("planning_required", "restore missing or changed requirements in spec.md: " + ", ".join(changed))
    if not planned:
        result["coverage"] = "undeclared"
        return
    ids = set(doc.value("Acceptance criteria").replace(",", " ").split())
    if not doc.value("Acceptance").strip() or planned.keys() - ids:
        raise Stop("planning_required", "declare Acceptance and named criteria for requirements: "
                   + ", ".join(sorted(planned.keys() - ids or planned)))
    result.update(coverage="mapped", requirement_count=len(planned))


def _check_tools(doc):
    """Check simple executable names only. Project probes own compound shell commands."""
    for key in ("Preflight", "Build", "Test", "Typecheck", "Lint", "Security"):
        command = doc.value(key).strip()
        if not command or any(char in command for char in "&|;<>"):
            continue
        tool = command.split()[0]
        if not re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_.+-]*", tool) or shutil.which(tool):
            continue
        if os.name == "nt":
            # cmd built-ins do not necessarily have executable files on PATH.
            if tool.lower() in ("call", "cd", "copy", "del", "dir", "echo", "exit", "for", "if", "set", "type"):
                continue
        elif checks.smoke("command -v -- " + tool, timeout=1, max_output=512).ok:
            continue
        raise Stop("blocked", "preflight: " + key + " executable unavailable: " + tool)


def check(top, config, launcher, result, *, approved=None):
    """Execute only a committed project probe or one from the explicitly approved plan."""
    result["preflight"] = "failed"
    launch.get(launcher)
    if launcher.startswith("fake:") and not (top / launcher[5:]).is_file():
        raise Stop("blocked", "preflight: launcher script unavailable", 16)
    if launcher in ("codex", "claude") and not shutil.which(launcher):
        raise Stop("blocked", "preflight: agent launcher unavailable: " + launcher, 16)
    if config.is_symlink():
        raise Stop("blocked", "preflight: commands must be a regular file")
    doc = approved or commands.optional(config)
    if doc.errors:
        raise Stop("blocked", "preflight: " + doc.errors[0])
    if config.is_file() and not doc.value("Test").strip():
        raise Stop("blocked", "preflight: commands.md needs a Test fallback")
    if doc.value("Acceptance criteria") and not doc.value("Acceptance"):
        raise Stop("blocked", "preflight: named criteria need an Acceptance command")
    _check_tools(doc)
    probe = doc.value("Preflight").strip()
    if not probe:
        result["preflight"] = "no_probe"
        return
    baseline = git.head(top)
    if config.resolve() != config or not direct.clean(top):
        raise Stop("blocked", "preflight needs a clean project and a regular commands file")
    if not approved and git.show_text(baseline + ":" + config.relative_to(top).as_posix(), top) != doc.text:
        raise Stop("blocked", "preflight needs clean, committed project commands")
    outcome = checks.smoke(probe, timeout=1, cwd=top, max_output=8192, env=launch._environment())
    if git.head(top) != baseline or not direct.clean(top):
        raise Stop("blocked", "preflight changed the checkout; inspect and restore it before retrying")
    if not outcome.ok:
        reason = "timed out" if outcome.timed_out else "exited " + str(outcome.code)
        raise Stop("blocked", "preflight " + reason + ". Check the Preflight command in " +
                   config.relative_to(top).as_posix() + " on this runner")
    result["preflight"] = "passed"
