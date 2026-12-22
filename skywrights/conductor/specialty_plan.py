"""Read specialty metadata directly from the approved plan commit."""

import os
import subprocess
from pathlib import Path

from skywrights.conductor.errors import Stop
from skywrights.infra import git
from skywrights.plan import specialties, tickets


def _git_blobs(objects, *, cwd):
    if not objects:
        return {}
    result = subprocess.run(
        ["git", "--no-replace-objects", "cat-file", "--batch"], cwd=cwd,
        input=("".join(obj + "\n" for obj in objects.values())).encode("ascii"),
        capture_output=True, check=False,
    )
    if result.returncode:
        raise Stop("cannot read the committed plan files")
    files = {}
    offset = 0
    for name, obj in objects.items():
        sep = result.stdout.find(b"\n", offset)
        header = result.stdout[offset:sep].split()
        if sep < 0 or len(header) != 3 or header[:2] != [obj.encode("ascii"), b"blob"] or not header[2].isdigit():
            raise Stop("cannot read the committed plan file %s" % name)
        end = sep + 1 + int(header[2])
        if result.stdout[end:end + 1] != b"\n":
            raise Stop("cannot read the committed plan file %s" % name)
        files[name] = result.stdout[sep + 1:end]
        offset = end + 1
    return files


def relative_path(top, cwd, path):
    try:
        # Normalize the checkout anchor (including Windows short temp paths). Keep the
        # candidate's components lexical so worktree symlinks cannot redirect a pinned read.
        path = Path(path)
        if path.is_absolute() and path.is_relative_to(cwd):
            path = path.relative_to(cwd)
        return Path(os.path.abspath(cwd.resolve() / path)).relative_to(top.resolve()).as_posix()
    except ValueError:
        return None


def _blobs(top, revision, paths, registry_path=None):
    result = git._git("--no-replace-objects", "ls-tree", "-l", "-z", revision, "--",
                      *(":(literal)" + path for path in paths), cwd=top, check=False)
    if result.returncode:
        raise Stop("cannot read role specialties at %s" % revision[:12])
    objects = {}
    for entry in result.stdout.split("\0"):
        if not entry:
            continue
        meta, _, path = entry.partition("\t")
        mode, kind, obj, size = meta.split()
        if mode not in ("100644", "100755") or kind != "blob":
            raise Stop("role specialties require a regular committed file at %s" % path)
        if path == registry_path and int(size) > specialties.MAX_REGISTRY_BYTES:
            raise Stop("%s exceeds %d bytes" % (specialties.REGISTRY_FILE, specialties.MAX_REGISTRY_BYTES))
        objects[path] = obj
    try:
        return _git_blobs(objects, cwd=top)
    except Stop as err:
        raise Stop("cannot read committed role specialty files at %s" % revision[:12]) from err


def _registry(files, path):
    if path not in files:
        return specialties.BUILTIN_SPECIALTIES
    return specialties.parse_registry(files[path].decode("utf-8"))


def _text(files, path):
    return files.get(path, b"").decode("utf-8", "surrogateescape")


def read_text(top, cwd, revision, path):
    """Read an optional, regular UTF-8 file from a trusted plan tree."""
    relative = relative_path(top, cwd, path)
    if relative is None:
        return ""
    files = _blobs(top, revision, [relative])
    try:
        return files.get(relative, b"").decode("utf-8")
    except UnicodeDecodeError as err:
        raise Stop("committed role specialty file %s must be UTF-8" % relative) from err


def read_selection(top, cwd, revision, plan, commands, ticket=None):
    """Resolve approved selections without consulting the worktree's metadata."""
    if top is None:
        return {}
    plan_path = relative_path(top, cwd, plan)
    if plan_path is None:
        return {}
    registry_path = plan_path + "/" + specialties.REGISTRY_FILE
    commands_path = relative_path(top, cwd, commands)
    ticket_path = relative_path(top, cwd, ticket) if ticket else None
    paths = [path for path in (registry_path, commands_path, ticket_path) if path is not None]
    files = _blobs(top, revision, paths, registry_path)
    try:
        return specialties.resolve_specialties(_text(files, ticket_path), commands_text=_text(files, commands_path),
                                               registry=_registry(files, registry_path))
    except ValueError as err:
        raise Stop("invalid specialty configuration at %s: %s" % (revision[:12], err)) from err


def validate(c, revision):
    """Validate committed specialty metadata prior to a fresh start or re-plan."""
    cwd = Path.cwd()
    plan = relative_path(c.top, cwd, c.plan)
    commands = relative_path(c.top, cwd, c.commands)
    if plan is None or commands is None:
        return
    registry_path = plan + "/" + specialties.REGISTRY_FILE
    folder = tickets.ticket_folder(plan).as_posix()
    labels = "|".join(specialties.LABELS.values())
    # Find candidates in one Git call. A legacy plan usually needs no ticket blob reads.
    result = git._git("--no-replace-objects", "grep", "-l", "-z", "-a", "--no-textconv", "-E",
                      "^(%s)( default)?:" % labels, revision, "--", ":(literal)" + commands,
                      ":(glob)" + folder + "/[0-9][0-9]*-*.md", cwd=c.top, check=False)
    if result.returncode not in (0, 1):
        raise Stop("cannot scan the committed plan for role specialties at %s" % revision[:12])
    matches = [entry.split(":", 1)[1] for entry in result.stdout.split("\0") if entry]
    files = _blobs(c.top, revision, [registry_path] + matches, registry_path)
    path = registry_path
    try:
        registry = _registry(files, path)
        path = commands
        specialties.validate_fields(specialties.feature_defaults(_text(files, commands)), registry, defaults=True)
        for path in matches:
            if path != commands:
                specialties.validate_fields(specialties.ticket_fields(_text(files, path)), registry)
    except ValueError as err:
        raise Stop("invalid specialty configuration at %s in %s: %s" % (revision[:12], path, err)) from err


def pin(c, *, allow_unborn=False):
    """Freeze both selections and their absence before any builder changes a ticket."""
    revision = git.commit_sha("HEAD", cwd=c.top)
    if revision:
        validate(c, revision)
    elif not allow_unborn:
        raise Stop("commit the plan before dispatching the first ticket")
    c.all["specialty_sha"] = revision or "awaiting-first-commit"
