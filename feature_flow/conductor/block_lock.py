"""Serialize trusted conductor edits in the feature worktree."""

import hashlib
import json
import os
import re
from contextlib import contextmanager
from pathlib import Path

from feature_flow.conductor.errors import Stop
from feature_flow.infra import git, state
from feature_flow.infra.block_evidence import KEY

_TRUST = re.compile(r"[0-9a-f]{16}\.([0-9a-f]{16})\Z")


class CheckpointChanged(Exception):
    """The state changed before the conductor acquired the feature lock."""


def _acquire(handle):
    if os.name == "nt":
        import msvcrt

        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl

        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)


def _state_half(top, folder, feature):
    """Match the state half provided by the trusted runner once the feature lock is held."""
    whole = hashlib.sha256()
    paths = sorted(state.file_path(folder, feature, kind) for kind in ("state", "findings"))
    for path in paths:
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise Stop("Block Flow requires regular trusted state files")
        value = state.read_bytes(path)
        if value is not None:
            whole.update(path.relative_to(top).as_posix().encode("utf-8") + b"\0")
            whole.update(hashlib.sha256(value).hexdigest().encode("ascii") + b"\0")
    return whole.hexdigest()[:16]


@contextmanager
def serialized(feature, command, trusted):
    if not trusted:
        yield
        return
    top = git.toplevel()
    if top is None:
        yield
        return
    top = top.resolve()
    path = Path(os.environ.get("FLOW_DIR") or "plans") / feature / "flow.json"
    folder = top / state.STATE_DIR
    saved = state.read_bytes(state.state_path(folder, feature))
    has_pin = any(line.startswith((KEY + "=").encode()) for line in (saved or b"").splitlines())
    # Legacy-mode sessions can also write a specialty handoff when reading a prompt.
    # Serialize newly pinned runs (and their initial start) against peer state updates.
    specialty_run = any(line.startswith(b"specialty_sha=") for line in (saved or b"").splitlines())
    step = os.environ.get("FLOW_TRUST_STEP")
    if not (step or command == "start" or specialty_run or path.exists() or path.is_symlink() or has_pin):
        yield
        return
    if folder.resolve() != folder:
        raise Stop("Block Flow requires a trusted state directory without symlinks")
    try:
        folder = state.state_dir(top)
    except OSError as err:
        raise Stop("cannot write the flow state in %s: %s" % (folder, err.strerror)) from err
    lock = state.file_path(folder, feature, "lock")
    try:
        if lock.is_symlink():
            raise Stop("Block Flow requires a regular feature lock")
        handle = lock.open("a+b")
    except OSError as err:
        raise Stop("cannot open the Block Flow feature lock") from err
    with handle:
        handle.seek(0)
        try:
            _acquire(handle)
        except OSError as err:
            raise CheckpointChanged("another conductor command is handling this feature") from err
        trust = os.environ.get("FLOW_TRUST", "")
        match = _TRUST.fullmatch(trust)
        actual = _state_half(top, folder, feature)
        expected = match[1] if match else None
        if step:
            # A child that started late after losing its supervisor must still own this invocation.
            record = state.file_path(folder, feature, "step")
            try:
                with record.open(encoding="utf-8") as saved_step:
                    active = json.loads(saved_step.read(8192))
            except (OSError, ValueError):
                active = None
            if not isinstance(active, dict) or active.get("id") != step or "after" in active:
                raise CheckpointChanged("the supervisor no longer owns this conductor command")
            expected = os.environ.get("FLOW_TRUST_STEP_STATE")
        if expected is not None and actual != expected:
            raise CheckpointChanged(
                "the trusted state changed while acquiring the feature lock; use the latest TRUST digest"
            )
        if trust == "new" and command != "start" and has_pin:
            raise Stop("use the last TRUST digest for this Block Flow, or explicitly take over with start")
        yield
