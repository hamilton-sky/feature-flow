"""Project-owned readiness checks and requirement traceability for the run entry point."""

import os
from pathlib import Path
import re
import shutil

from skywrights.commands import launch
from skywrights.commands.decisions import Stop
from skywrights.conductor import footprint, settings
from skywrights.infra import envvars, git, runner
from skywrights.plan import commands, modes, tickets
from skywrights.verify import checks, direct, proof


def plan_obligations(top, folder, doc, mode, result):
    """Apply the route's guarantees to supplied plans as well as generated drafts."""
    modes.resolve({}, commands.mode(folder), doc.value("Profile"))
    if mode == "explore":
        raise Stop("clarification_required", "Choose Feature or Careful after discovery before building.", 10)
    if mode == "careful":
        if not doc.value("Acceptance").strip() or not doc.value("Acceptance criteria").replace(",", " ").split():
            raise Stop("planning_required", "Careful requires Acceptance and named Acceptance criteria")
        if settings.gate_every(doc.value("Gate"), "careful")[1] != settings.EACH:
            raise Stop("planning_required", "Careful requires the full gate on every ticket")
        return
    paths = tickets.ticket_files(tickets.ticket_folder(folder))
    project = commands.optional(commands.project(top))
    protected = [".git/", ".skywrights/", ".github/", ".agents/", ".claude/",
                 (top / (envvars.get("dir") or "plans")).relative_to(top).as_posix() + "/"]
    for rules in (project, doc):
        protected += tickets.sensitive_patterns(rules.text) + tickets.rules_paths(rules.text)
    for path in paths:
        text = Path(path).read_text(encoding="utf-8")
        if tickets.status_of_text(text) in ("parked", "wontfix"):
            continue
        for pattern in footprint.touches(text) or []:
            if (tickets.matches_sensitive(pattern, protected) or
                    ((pattern.endswith("/") or footprint.literal(pattern) != pattern)
                     and not footprint.disjoint([pattern], protected))):
                result["next_route"] = "careful"
                raise Stop("escalation_required", "ticket %s includes a protected path. Review it in Careful."
                           % tickets.number(path), 11)
        if mode == "fix" and (not proof.wants_test_first(text) or not proof.checks_in(text)
                              or not re.search(r"(?mi)^Type:[ \t]*fix\b", text.partition("\n## ")[0])):
            raise Stop("planning_required", "Fix requires one test-first fix ticket with a reproduction check")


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
    for key in ("Preflight", "Build", "Test", "Quick", "Typecheck", "Lint", "Security", "Smoke", "Acceptance"):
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
    if launcher:
        launch.get(launcher)
    if launcher and launcher.startswith("fake:") and not (top / launcher[5:]).is_file():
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
    outcome = checks.smoke(probe, timeout=1, cwd=top, max_output=8192, env=runner.environment())
    if git.head(top) != baseline or not direct.clean(top):
        raise Stop("blocked", "preflight changed the checkout; inspect and restore it before retrying")
    if not outcome.ok:
        reason = "timed out" if outcome.timed_out else "exited " + str(outcome.code)
        raise Stop("blocked", "preflight " + reason + ". Check the Preflight command in " +
                   config.relative_to(top).as_posix() + " on this runner")
    result["preflight"] = "passed"
