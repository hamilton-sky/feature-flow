"""Validate the executable subset against the built-in mode and frozen project bindings."""

import json
import os
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from feature_flow.infra import git
from feature_flow.infra.block_evidence import digest, encode, reject_constant, unique_object
from feature_flow.conductor.errors import Stop
from feature_flow.plan import commands as plan_commands
from feature_flow.plan import block_catalog, block_modes, block_modes_v3, block_ratchet, modes, specialties, tickets

_MAX_INPUT = 256 * 1024
_BINDING = re.compile(r"Block check ([A-Za-z][A-Za-z0-9_-]{0,63}):[ \t]+`([^`\r\n]+)`[ \t]*\Z")
_TICKET_BOUNDARIES = ("before_build", "after_build", "after_review", "on_fail")
BOUNDARIES = _TICKET_BOUNDARIES + ("after_tickets",)
_ROOT_KINDS = {"ticket": ("when", "decide", "ask_human", "run_check"), "feature": ("when", "run_check")}
_ROUTE_WORDS = ("build", "stop")


@dataclass(frozen=True)
class Admission:
    mode: str
    checks: tuple
    commands: dict
    version: int = 1
    boundaries: dict = field(default_factory=dict)  # boundary -> root steps, in flow order (version 2)
    routed: dict = field(default_factory=dict)  # step id -> step reached through a route (version 2)


def _git(c, *args):
    return git._git("--no-replace-objects", *args, cwd=c.top, check=False)


def plan_path(c):
    path = c.plan.absolute()
    if ".." in path.parts:
        raise Stop("Block Flow requires a plan path without symlinks or '..'")
    rel = _below(path, c.top)
    if rel is None:
        raise Stop("Block Flow requires a plan inside the current worktree")
    here = path.parents[len(rel.parts) - 1] if rel.parts else path
    for part in rel.parts:
        here = here / part
        if here.is_symlink():
            raise Stop("Block Flow requires a plan path without symlinks or '..'")
    return rel.as_posix()


def _below(path, top):
    """The plan's path under the worktree. Windows can spell one folder two ways
    (C:/Users/RUNNER~1 and C:/Users/runneradmin), so fall back to same-folder checks."""
    try:
        return path.relative_to(top)
    except ValueError:
        pass
    for parent in path.parents:
        try:
            if os.path.samefile(parent, top):
                return path.relative_to(parent)
        except OSError:
            continue
    return None


def command_path(c, path):
    shared = plan_commands.project()
    return shared.as_posix() if getattr(c, "commands", None) == shared else path + "/commands.md"


def blobs(c, path, revision, *, match_worktree=False, repair_draft=False):
    """Read exact committed plan blobs. A draft repair may replace only the flow blob."""
    paths = {path + "/" + name: name for name in ("flow.json", "spec.md")}
    paths[command_path(c, path)] = "commands.md"
    registry = path + "/" + specialties.REGISTRY_FILE
    found = _git(c, "ls-tree", "-z", "-r", revision, "--", *paths, registry)
    if found.returncode != 0:
        raise Stop("cannot read the committed Block Flow plan at %s" % revision)
    objects = {}
    for entry in found.stdout.rstrip("\0").split("\0") if found.stdout else ():
        meta, _, rel = entry.partition("\t")
        mode, kind, obj = meta.split()
        if rel == registry:
            # Only a version 2 review specialty reads it, and a link or odd file cannot register profiles.
            if mode in ("100644", "100755") and kind == "blob":
                objects[specialties.REGISTRY_FILE] = obj
            continue
        if mode not in ("100644", "100755") or kind != "blob" or rel not in paths:
            raise Stop("Block Flow requires a regular committed file at %s" % rel)
        objects[paths[rel]] = obj
    files = dict.fromkeys((*paths.values(), specialties.REGISTRY_FILE))
    files.update(_git_blobs(objects, cwd=c.top))
    if match_worktree:
        for rel, name in paths.items():
            worktree = _worktree_file(c.top / rel)
            if repair_draft and name == "flow.json":
                files[name] = worktree
            elif worktree != files[name] and not _same_after_eol(c, rel, worktree, files[name], objects.get(name)):
                raise Stop("Block Flow file %s must match the committed plan" % rel)
    return files


def _git_blobs(objects, *, cwd):
    if not objects:
        return {}
    result = subprocess.run(
        ["git", "--no-replace-objects", "cat-file", "--batch"], cwd=cwd,
        input=("".join(obj + "\n" for obj in objects.values())).encode("ascii"),
        capture_output=True, check=False,
    )
    if result.returncode:
        raise Stop("cannot read the committed Block Flow files")
    files = {}
    offset = 0
    for name, obj in objects.items():
        sep = result.stdout.find(b"\n", offset)
        header = result.stdout[offset:sep].split()
        if sep < 0 or len(header) != 3 or header[:2] != [obj.encode("ascii"), b"blob"] or not header[2].isdigit():
            raise Stop("cannot read the committed Block Flow file %s" % name)
        end = sep + 1 + int(header[2])
        if result.stdout[end:end + 1] != b"\n":
            raise Stop("cannot read the committed Block Flow file %s" % name)
        files[name] = result.stdout[sep + 1:end]
        offset = end + 1
    return files


def _same_after_eol(c, rel, worktree, committed, obj):
    """True when the worktree file differs from its committed blob only by the line endings git's own checkout
    conversion gives it (core.autocrlf, an eol attribute): with CRLF made LF the bytes are the blob's, and git
    cleans the file back to that very blob. Any other difference, approval lines included, is not the same."""
    if worktree is None or committed is None or not obj or b"\r\n" not in worktree:
        return False
    if worktree.replace(b"\r\n", b"\n") != committed:
        return False
    cleaned = _git(c, "hash-object", "--path", rel, "--", rel)
    return cleaned.returncode == 0 and cleaned.stdout.strip() == obj


def _worktree_file(file):
    try:
        if file.is_symlink() or (file.exists() and not file.is_file()):
            raise Stop("Block Flow requires a regular worktree file at %s" % file)
        return git.as_stored(file, file.read_bytes()) if file.is_file() else None
    except OSError as err:
        raise Stop("cannot read Block Flow file %s" % file) from err


def pins(files):
    return {key: digest(files[file]) if files[file] is not None else None for key, file in (
        ("flow_digest", "flow.json"), ("commands_digest", "commands.md"), ("spec_digest", "spec.md"),
    )}


def _commands(text):
    found = {}
    for line in text.splitlines():
        if not line.startswith("Block check "):
            continue
        match = _BINDING.fullmatch(line)
        if match is None:
            raise Stop("named verification must use Block check <id>: `command` in commands.md")
        name, value = match.groups()
        if name in found or not value.strip():
            raise Stop("ambiguous or empty Block check %s in commands.md" % name)
        if value.startswith("<") or "\0" in value:
            raise Stop("Block check %s requires a concrete command" % name)
        found[name] = value
    return found


def admit(c, files, revision):
    raw = files["flow.json"]
    if raw is None:
        raise Stop("the approved Block Flow file flow.json is missing")
    if len(raw) > _MAX_INPUT or len(files["commands.md"] or b"") > _MAX_INPUT:
        raise Stop("Block Flow plan exceeds the supported input size")
    try:
        flow = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object, parse_constant=reject_constant)
        commands = (files["commands.md"] or b"").decode("utf-8")
        findings = block_catalog.validate_flow(flow)
    except (ValueError, RecursionError, block_catalog.BlockValidationUnavailable) as err:
        raise Stop("cannot admit Block Flow: %s" % err) from err
    v2 = isinstance(flow, dict) and flow.get("version") == 2
    v3 = isinstance(flow, dict) and flow.get("version") == 3
    invalid = None
    if not findings["valid"]:
        issue = findings["issues"][0]
        invalid = "invalid Block Flow at %s: %s" % (issue["path"], issue["message"])
        # A flow that only fails the floor still gets the unsafe and template messages first.
        if not ((v2 or v3) and all(item["code"] == "floor" for item in findings["issues"])):
            raise Stop(invalid)
    try:
        written = tickets.commands_text_value(commands, "Mode")
        if getattr(c, "commands", None) == plan_commands.project():
            written = plan_commands.shared_mode((files["spec.md"] or b"").decode("utf-8", "surrogateescape"), commands)
        mode, _ = modes.resolve({}, written, tickets.commands_text_value(commands, "Profile"))
    except modes.UnknownProfile as err:
        raise Stop(str(err)) from err
    mode = mode or "fix"
    if files["commands.md"] is None or flow["flow"] != mode or (c.settings.mode or "fix") != mode:
        raise Stop("Block Flow must match the approved mode in commands.md and the conductor's effective mode")
    if (v2 or v3) and flow.get("unsafe"):
        raise Stop("Block Flow marked unsafe cannot run: %s" % flow["unsafe"])
    if v3:
        return _admit_v3(c, flow, mode, commands, revision, invalid)
    template = block_modes.mode_flow(mode)
    steps = flow["steps"]
    base_count = len(template["steps"])
    base, ownership = block_ratchet.base_steps(steps[:base_count], template["steps"])
    intact = encode(base) == encode(template["steps"]) and (v2 or encode(flow["version"]) == encode(template["version"]))
    if not intact:
        raise Stop("Block Flow must keep the built-in %s template intact" % mode)
    if invalid:
        raise Stop(invalid)
    bindings = _commands(commands)
    registered = set()
    extras = []
    named = []  # every check row that names a ticket, scheduled or hung at a boundary
    boundaries, routed = {name: [] for name in BOUNDARIES}, {}
    for step in steps[base_count:]:
        found = (_extra_v2(step, steps[base_count:], mode, ownership, bindings, files, boundaries, routed)
                 if v2 else (_extra(step, ownership, bindings), True))
        if found is None:
            continue
        check, scheduled = found
        named.append(check)
        if not scheduled:
            continue
        if check["check_id"] in registered:
            raise Stop("Block Flow check %s is already scheduled" % check["check_id"])
        registered.add(check["check_id"])
        extras.append(check)
    if any("ticket" in item for item in named):
        known = _ticket_numbers(c, revision)
        for check in named:
            if "ticket" in check and check["ticket"] not in known:
                raise Stop("Block Flow check %s names unknown ticket %s" % (check["id"], check["ticket"]))
    if not v2:
        return Admission(mode, tuple(extras), bindings)
    return Admission(mode, tuple(extras), bindings, 2, {name: tuple(found) for name, found in boundaries.items()}, routed)


def _admit_v3(c, flow, mode, commands, revision, invalid):
    """Admit a version 3 flow: valid, and its class against the mode's template is not forbidden."""
    if invalid:
        raise Stop(invalid)
    bindings = _commands(commands)
    template = block_modes_v3.mode_flow_v3(mode)
    known = {step["inputs"]["check_id"] for step in template["steps"] if step["type"] == "run_check"}
    found = block_ratchet.classify(template, flow, checks=known | set(bindings))
    if found["class"] == "forbidden":
        change = next(item for item in found["changes"] if item["class"] == "forbidden")
        raise Stop("Block Flow %s: %s" % (change["step"] or "flow", change["why"]))
    steps = flow["steps"]
    _, ownership = block_ratchet.base_v3(steps, template["steps"])
    original = {step["id"] for step in template["steps"]}
    checks = []
    tickets_due = {}
    for step in steps:
        ident, kind, inputs = step["id"], step["type"], step["inputs"]
        if kind == "tester" and "after_ticket" in inputs:
            tickets_due[ident] = inputs["after_ticket"]
        elif ident not in original:
            if kind in ("consult", "scout") and ownership.get(ident) == "ticket":
                continue
            if kind == "handoff" and ownership.get(ident) != "ticket":
                continue
            # V3 validates dependency order against the floor before scheduling the check.
            scope = ownership.get(ident)
            if (kind != "run_check" or scope not in ("ticket", "feature") or not step["reason"].strip()
                    or set(inputs) != ({"check_id", "ticket"} if scope == "ticket" else {"check_id"})):
                raise _unsupported(ident, "expected a registered check at a ticket or feature boundary")
            check = _check(ident, scope, inputs, step["reason"], bindings)
            if any(row["check_id"] == check["check_id"] for row in checks):
                raise Stop("Block Flow check %s is already scheduled" % check["check_id"])
            checks.append(check)
            if "ticket" in check:
                tickets_due[ident] = check["ticket"]
    if tickets_due:
        numbers = _ticket_numbers(c, revision)
        for ident, number in tickets_due.items():
            if number not in numbers:
                raise Stop("Block Flow step %s names unknown ticket %s" % (ident, number))
    return Admission(mode, tuple(checks), bindings, 3)


def _extra(step, ownership, bindings):
    ident = step["id"]
    scope = ownership.get(ident)
    inputs = step["inputs"]
    if step["type"] == "run_check" and step["reason"].strip():
        if scope == "feature" and step.get("needs") == ["tickets"] and set(inputs) == {"check_id"}:
            return _check(ident, scope, inputs, step["reason"], bindings)
        if scope == "ticket" and step.get("needs") == ["build"] and set(inputs) == {"check_id", "ticket"}:
            return _check(ident, scope, inputs, step["reason"], bindings)
    raise Stop("unsupported Block Flow step %s: add a named run_check at an approved verification boundary" % ident)


def _unsupported(ident, why):
    return Stop("unsupported Block Flow step %s: %s" % (ident, why))


def _children(step):
    inputs = step["inputs"]
    if step["type"] == "when":
        found = list(inputs["then"]) + list(inputs.get("otherwise", []))
    else:
        found = [child for option in inputs["options"] for child in option.get("then", [])]
    return [child for child in found if child not in _ROUTE_WORDS]


def _root_boundary(ident, appended, ownership, owners):
    """The boundary of the root step that a route leads to, or None when no root owns the step."""
    seen = set()
    while ident not in ownership:
        if ident in seen or ident not in owners:
            return None
        seen.add(ident)
        ident = owners[ident]
    return appended[ident].get("at")


def _registered_specialties(files):
    raw = files.get(specialties.REGISTRY_FILE)
    try:
        if raw is None:
            return specialties.BUILTIN_SPECIALTIES["reviewer"]
        return specialties.parse_registry(raw.decode("utf-8"))["reviewer"]
    except (ValueError, UnicodeError) as err:
        raise Stop("cannot admit Block Flow: %s" % err) from err


def _extra_v2(step, appended, mode, ownership, bindings, files, boundaries, routed):
    """Admit one appended step of a version 2 flow: None, or (check row, whether it is scheduled as a check)."""
    ident, kind, inputs = step["id"], step["type"], step["inputs"]
    scope = ownership.get(ident)
    by_id = {item["id"]: item for item in appended}
    owners = {child: item["id"] for item in appended if item["type"] in ("when", "decide", "ask_human")
              for child in _children(item) if child in by_id}
    if scope:
        at = step.get("at")
        if kind == "run_check" and at is None:
            return _extra(step, ownership, bindings), True
        if (kind == "run_check" and at in (_TICKET_BOUNDARIES if scope == "ticket" else ("after_tickets",))
                and set(inputs) == {"check_id"} and "needs" not in step and step["reason"].strip()):
            boundaries[at].append(step)  # names no ticket: the check runs for each ticket at its boundary
            return _check(ident, scope, inputs, step["reason"], bindings), False
        if at not in (_TICKET_BOUNDARIES if scope == "ticket" else ("after_tickets",)):
            raise _unsupported(ident, "hang it at an approved boundary with at")
        if mode == "small" and at == "after_review":
            raise Stop("Block Flow step %s hangs after review, which small mode defers to the feature review" % ident)
        if kind not in _ROOT_KINDS[scope]:
            raise _unsupported(ident, "only %s hang at %s" % (", ".join(_ROOT_KINDS[scope]), at))
        boundaries[at].append(step)
        return (_extra(step, ownership, bindings), False) if kind == "run_check" else None
    if mode == "explore":
        raise _unsupported(ident, "an explore flow has no ticket boundary to hang it at")
    at = _root_boundary(ident, by_id, ownership, owners)
    if at is None or "at" in step:
        raise _unsupported(ident, "hang it at an approved boundary or route to it from a step that is")
    if at == "after_tickets" and kind not in ("run_check", "when"):
        raise _unsupported(ident, "only run_check and when act after the tickets")
    if kind == "run_check" and set(inputs) == {"check_id"} and step["reason"].strip():
        _check(ident, "ticket", inputs, step["reason"], bindings)
    elif kind == "review" and inputs.get("scope") == "ticket":
        name = inputs.get("specialty")
        if name is not None and name not in _registered_specialties(files):
            raise Stop("Block Flow review %s names specialty %s, which is not a registered reviewer specialty"
                       % (ident, name))
    elif kind == "agent" and inputs.get("access") == "read" and inputs.get("role") in block_ratchet.CONSULT_ROLES:
        pass
    elif kind not in ("when", "decide", "ask_human"):
        raise _unsupported(ident, "a route may reach a run_check, a ticket review, a read-only consult, "
                                  "a when, a decide or an ask_human")
    routed[ident] = step
    return None


def _check(ident, scope, inputs, reason, bindings):
    check = inputs["check_id"]
    if check not in bindings:
        raise Stop("Block Flow check %s is not registered in the frozen commands.md" % check)
    return {"id": ident, "reason": reason, "boundary": scope, **inputs}


def _ticket_numbers(c, revision):
    if (os.environ.get("FLOW_TICKETS") or "tasks") != "tasks":
        raise Stop("ticket-scoped Block Flow checks require the approved tasks directory")
    result = _git(c, "ls-tree", "-r", "--name-only", "-z", revision, "--", plan_path(c) + "/tasks/")
    if result.returncode:
        raise Stop("cannot read the approved tickets for Block Flow")
    folder = plan_path(c) + "/tasks"
    return {tickets.number(name) for name in result.stdout.split("\0")
            if name.endswith(".md") and Path(name).parent.as_posix() == folder}
