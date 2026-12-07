"""Validate the executable subset against the built-in mode and frozen project bindings."""

import json
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from feature_flow.infra import git
from feature_flow.infra.block_evidence import digest, encode, reject_constant, unique_object
from feature_flow.conductor.errors import Stop
from feature_flow.plan import block_catalog, block_modes, modes, tickets

_MAX_INPUT = 256 * 1024
_BINDING = re.compile(r"Block check ([A-Za-z][A-Za-z0-9_-]{0,63}):[ \t]+`([^`\r\n]+)`[ \t]*\Z")


@dataclass(frozen=True)
class Admission:
    mode: str
    checks: tuple
    commands: dict


def _git(c, *args):
    return git._git("--no-replace-objects", *args, cwd=c.top, check=False)


def plan_path(c):
    path = c.plan.absolute()
    try:
        rel = path.relative_to(c.top)
    except ValueError as err:
        raise Stop("Block Flow requires a plan inside the current worktree") from err
    if ".." in rel.parts or path.resolve() != path:
        raise Stop("Block Flow requires a plan path without symlinks or '..'")
    return rel.as_posix()


def blobs(c, path, revision, *, match_worktree=False, repair_draft=False):
    """Read exact committed plan blobs. A draft repair may replace only the flow blob."""
    names = ("flow.json", "commands.md", "spec.md")
    paths = {path + "/" + name: name for name in names}
    found = _git(c, "ls-tree", "-z", "-r", revision, "--", *paths)
    if found.returncode != 0:
        raise Stop("cannot read the committed Block Flow plan at %s" % revision)
    objects = {}
    for entry in found.stdout.rstrip("\0").split("\0") if found.stdout else ():
        meta, _, rel = entry.partition("\t")
        mode, kind, obj = meta.split()
        if mode not in ("100644", "100755") or kind != "blob" or rel not in paths:
            raise Stop("Block Flow requires a regular committed file at %s" % rel)
        objects[paths[rel]] = obj
    files = dict.fromkeys(names)
    files.update(_git_blobs(objects, cwd=c.top))
    if match_worktree:
        for rel, name in paths.items():
            worktree = _worktree_file(c.top / rel)
            if repair_draft and name == "flow.json":
                files[name] = worktree
            elif worktree != files[name]:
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


def _worktree_file(file):
    try:
        if file.is_symlink() or (file.exists() and not file.is_file()):
            raise Stop("Block Flow requires a regular worktree file at %s" % file)
        return file.read_bytes() if file.is_file() else None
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
    if not findings["valid"]:
        issue = findings["issues"][0]
        raise Stop("invalid Block Flow at %s: %s" % (issue["path"], issue["message"]))
    try:
        mode, _ = modes.resolve({}, tickets.commands_text_value(commands, "Mode"),
                                tickets.commands_text_value(commands, "Profile"))
    except modes.UnknownProfile as err:
        raise Stop(str(err)) from err
    mode = mode or "fix"
    if files["commands.md"] is None or flow["flow"] != mode or (c.settings.mode or "fix") != mode:
        raise Stop("Block Flow must match the approved mode in commands.md and the conductor's effective mode")
    template = block_modes.mode_flow(mode)
    steps = flow["steps"]
    base_count = len(template["steps"])
    base, ownership = _base_steps(steps[:base_count], template["steps"])
    if encode(flow["version"]) != encode(template["version"]) or encode(base) != encode(template["steps"]):
        raise Stop("Block Flow must keep the built-in %s template intact" % mode)
    bindings = _commands(commands)
    registered = set()
    extras = []
    for step in steps[base_count:]:
        check = _extra(step, ownership, bindings)
        if check["check_id"] in registered:
            raise Stop("Block Flow check %s is already scheduled" % check["check_id"])
        registered.add(check["check_id"])
        extras.append(check)
    if any("ticket" in item for item in extras):
        known = _ticket_numbers(c, revision)
        for check in extras:
            if "ticket" in check and check["ticket"] not in known:
                raise Stop("Block Flow check %s names unknown ticket %s" % (check["id"], check["ticket"]))
    return Admission(mode, tuple(extras), bindings)


def _base_steps(steps, template):
    """Strip only appended ownership links. Every built-in field and link must still match."""
    containers = {"build-approved": ("then", "feature"), "tickets": ("steps", "ticket")}
    by_id = {item["id"]: item["inputs"] for item in template}
    base = []
    ownership = {}
    for step in steps:
        ident = step["id"]
        if ident in containers and ident in by_id:
            key, scope = containers[ident]
            existing = by_id[ident][key]
            supplied = step["inputs"].get(key, [])
            if isinstance(supplied, list) and supplied[:len(existing)] == existing:
                ownership.update((child, scope) for child in supplied[len(existing):])
                step = dict(step, inputs=dict(step["inputs"], **{key: existing}))
        base.append(step)
    return base, ownership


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
