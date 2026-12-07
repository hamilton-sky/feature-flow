"""Serialize the trusted CLI's edits to an opt-in feature checkpoint."""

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
    files = {}
    for path in paths:
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise Stop("Block Flow requires regular trusted state files")
        value = state.read_bytes(path)
        if value is not None:
            files[path.relative_to(top).as_posix()] = hashlib.sha256(value).hexdigest()
    for path, file_hash in files.items():
        whole.update(path.encode("utf-8") + b"\0" + file_hash.encode("ascii") + b"\0")
    return whole.hexdigest()[:16], files


def _matches_saved_state(top, folder, feature, files):
    manifest = state.file_path(folder, feature, "trust")
    try:
        saved = json.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    paths = {state.file_path(folder, feature, kind).relative_to(top).as_posix() for kind in ("state", "findings")}
    return isinstance(saved, dict) and files == {key: saved[key] for key in paths if key in saved}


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
    if not (path.exists() or path.is_symlink() or has_pin):
        yield
        return
    if folder.resolve() != folder:
        raise Stop("Block Flow requires a trusted state directory without symlinks")
    folder = state.state_dir(top)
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
            raise Stop("another conductor command is handling this Block Flow feature") from err
        trust = os.environ.get("FLOW_TRUST", "")
        match = _TRUST.fullmatch(trust)
        actual, files = _state_half(top, folder, feature)
        if match and actual != match[1]:
            accepted = os.environ.get("FLOW_TRUST_ACCEPT") == "saved-state"
            if not accepted or not _matches_saved_state(top, folder, feature, files):
                raise Stop("the Block Flow state changed while acquiring the feature lock; use the latest TRUST digest")
        if trust == "new" and command != "start" and has_pin:
            raise Stop("use the last TRUST digest for this Block Flow, or explicitly take over with start")
        yield
