"""Resolve execution routes and preserve planning and review obligations across entry points."""

import json
from pathlib import PurePosixPath

from skywrights.plan import commands, modes, tickets
from skywrights.infra import envvars

ROUTES = ("auto", "quick") + tuple(modes.ORDER)


def covers(actual, required):
    """Whether the selected route covers the established implementation obligations."""
    if actual == required:
        return True
    if required == "explore":
        return False
    if actual == "careful":
        return True
    return (required == "quick" and actual in ("fix", "small", "feature")
            or required == "small" and actual == "feature")


def implementation_route(facts, selected, scope, top):
    if selected != "explore":
        return selected
    constrained, _, _ = choose("auto", dict(facts, route="small"), scope, top)
    if constrained == "careful":
        return "careful"
    assessed = facts.get("route")
    if assessed in ("quick", "fix", "small", "feature", "careful"):
        return assessed
    return facts.get("_required_route", "quick")


def reconcile(previous, current, top, allowed=()):
    """Carry implementation obligations through discovery and preserve established scope."""
    old, paths, _ = choose("auto", previous, [], top)
    new, updated, _ = choose("auto", current, paths or list(allowed), top)
    if paths and set(updated) != set(paths):
        raise ValueError("consultation changed the assessed scope")
    levels = ("low", "normal", "high")
    risk = max(previous.get("risk", "normal"), current.get("risk", "normal"), key=levels.index)
    old = implementation_route(previous, old, paths, top)
    new_required = implementation_route(current, new, updated, top)
    if covers(old, new_required):
        route = old
    elif covers(new_required, old):
        route = new_required
    else:
        raise ValueError("consultation returned incompatible planning routes")
    if new == "explore":
        return dict(current, route="explore", risk=risk, scope=updated, _required_route=route)
    return dict(current, route=route, risk=risk, scope=updated)


def checkpoint_path(folder, feature):
    return folder / ("routing-" + feature + ".json")


def read_checkpoint(path):
    if path.is_symlink():
        raise ValueError("invalid routing checkpoint")
    if not path.exists():
        return {}
    saved = json.loads(path.read_text(encoding="utf-8"))
    if (not isinstance(saved, dict) or not isinstance(saved.get("task"), str)
            or not isinstance(saved.get("facts"), dict) or not saved["facts"].get("route")):
        raise ValueError("invalid routing checkpoint")
    return saved


def choose(requested, assessment, allowed, top):
    if not isinstance(assessment, dict):
        raise ValueError("assessment must be an object")
    suggested = assessment.get("route", requested)
    if suggested not in ROUTES or suggested == "auto":
        raise ValueError("provide an assessment with a concrete route")
    risk = assessment.get("risk", "normal" if assessment else "low")
    paths = assessment.get("scope", allowed)
    if risk not in ("low", "normal", "high") or not isinstance(paths, list):
        raise ValueError("invalid risk or scope")
    for name in paths + allowed:
        if not isinstance(name, str) or not name or not name.isprintable() or "\\" in name or ":" in name:
            raise ValueError("scope needs repository-relative filenames")
        path = PurePosixPath(name)
        if (not path.parts or path.is_absolute() or ".." in path.parts or path.as_posix() != name
                or (top / name).resolve() != top / name or (top / name).is_dir()):
            raise ValueError("scope must name individual files inside the repository")
    if allowed and not set(paths).issubset(allowed):
        raise ValueError("assessment exceeds the supplied scope")
    route = suggested if requested == "auto" else requested
    reason = str(assessment.get("reason") or "explicit route")[:500]
    config = commands.project(top)
    if config.is_symlink():
        raise ValueError("project commands must be a regular file")
    doc = commands.optional(config)
    if doc.errors:
        raise ValueError(doc.errors[0])
    sensitive = tickets.sensitive_patterns(doc.text) + tickets.rules_paths(doc.text)
    plans = (top / (envvars.get("dir") or "plans")).resolve().relative_to(top)
    protected = [plans.as_posix() + "/", ".git/", ".skywrights/", ".github/", ".agents/", ".claude/"]
    if "explore" in (suggested, route):
        return "explore", paths, "requirements need clarification"
    if risk == "high" or any(tickets.matches_sensitive(p, sensitive + protected) for p in paths):
        return "careful", paths, "high risk or protected project path"
    if suggested == "careful" or (route in ("small", "fix", "quick") and suggested == "feature"):
        route = suggested
    if route == "quick" and suggested != "quick":
        route = suggested
    if route == "quick":
        if doc.value("Acceptance"):
            return "feature", paths, "Quick cannot run the project Acceptance command before and after a build"
        if risk != "low":
            return "feature", paths, "Quick requires a low-risk assessment"
        if any(tickets.matches_sensitive(p, commands.paths(doc.value("Shared"))) for p in paths):
            return "feature", paths, "Quick cannot change a Shared path"
    return route, paths, reason
