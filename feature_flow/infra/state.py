"""The conductor's state and log, kept in .feature-flow/state/ at the top of the worktree.

Not under .git: a normal Codex session cannot write there, and an unattended Claude session is
refused there. The folder ignores itself (its .gitignore is `*`), so it never dirties the tree.
The state file is key=value lines. It is parsed as plain text, never run as code.
"""

import hashlib
import os
import shutil
import tempfile
import time
from pathlib import Path

from feature_flow.infra import redaction

STATE_DIR = Path(".feature-flow") / "state"
KINDS = ("state", "log", "findings")
SEEN = {}  # "state"/"findings" -> the bytes this process last wrote or read there, None: no file


def local_path(path):
    """Resolve checkout aliases (including Windows short names), but reject links below the checkout."""
    path = Path(path)
    try:
        relative = path.absolute().relative_to(Path.cwd())
        return ".." not in relative.parts and path.resolve() == Path.cwd().resolve() / relative
    except (OSError, RuntimeError, ValueError):
        return False


def _remember(kind, data):
    if kind is not None:
        SEEN[kind] = data


def reported():
    """`<state sha256 or none> <findings sha256 or none>` for the bytes this process left, as far as it knows."""
    return " ".join(hashlib.sha256(SEEN[k]).hexdigest() if SEEN.get(k) is not None else "none"
                    for k in ("state", "findings"))


def read_bytes(path, kind=None):
    """The file's bytes, or None when there is none; remembered for reported() under kind
    ("state" or "findings"), when given."""
    path = Path(path)
    data = path.read_bytes() if path.is_file() else None
    _remember(kind, data)
    return data


def read_text(path, kind=None):
    data = read_bytes(path, kind)
    return None if data is None else data.decode("utf-8")


def write_text(path, text, kind=None):
    data = text.encode("utf-8")
    Path(path).write_bytes(data)
    _remember(kind, data)


def remove(path, kind=None):
    path = Path(path)
    if path.is_file():
        path.unlink()
    _remember(kind, None)


def state_dir(top):
    """The state folder under the worktree top, created with its ignore rule on first use."""
    path = Path(top) / STATE_DIR
    path.mkdir(parents=True, exist_ok=True)
    ignore = path / ".gitignore"
    if not ignore.is_file():
        ignore.write_text("*\n", encoding="utf-8")
    return path


def handoffs(folder, feature, *, create=True):
    """Keep lane and planning handoffs separate from similarly named features."""
    if not plain_feature(feature):
        raise ValueError("invalid feature name")
    folder = Path(folder).resolve()
    path = folder / "handoffs" / feature
    if path.resolve() != path:
        raise ValueError("redirected handoff directory")
    if create:
        path.mkdir(parents=True, exist_ok=True)
    return path


def file_path(folder, feature, kind):
    return Path(folder) / ("flow-%s.%s" % (feature, kind))


def plain_feature(feature):
    """Whether a feature name can be used as a single path component."""
    return (isinstance(feature, str) and bool(feature) and not feature.startswith("-")
            and feature not in (".", "..") and not any(c in feature for c in "/\\:\x00"))


def state_path(folder, feature):
    return file_path(folder, feature, "state")


def log_path(folder, feature):
    return file_path(folder, feature, "log")


def migrate(old_folder, new_folder, feature):
    """Carry a run an earlier version kept under .git into the new folder, owner included, so the
    owning session keeps its token. Only when the new folder has no state for the feature yet.
    The state file is copied last, so a half-done copy is retried. The old files are left alone."""
    if old_folder is None or state_path(new_folder, feature).is_file():
        return False
    if not state_path(old_folder, feature).is_file():
        return False
    for kind in reversed(KINDS):
        old = file_path(old_folder, feature, kind)
        if old.is_file():
            shutil.copyfile(str(old), str(file_path(new_folder, feature, kind)))
    return True


def lines(text):
    """The records of a state file: one per "\n" (save() never writes one inside a value), a trailing "\r"
    dropped. Unlike str.splitlines, a form feed or a line separator inside a value stays in the value."""
    out = (text or "").split("\n")
    if out and out[-1] == "":
        out.pop()
    return [line[:-1] if line.endswith("\r") else line for line in out]


def parse(text):
    data = {}
    for line in lines(text):
        key, sep, value = line.partition("=")
        if sep and key.strip():
            data[key.strip()] = value
    return data


def damage(text):
    """Why a state file's text is not one save() could have written, else None: a record that is not
    key=value, a key written twice, or a last record cut off before its newline."""
    if not text:
        return None
    if not text.endswith("\n"):
        return "its last line is cut off"
    seen = set()
    for number, line in enumerate(lines(text), 1):
        if not line.strip():
            continue
        key, sep, _ = line.partition("=")
        if not sep or not key.strip():
            return "line %d is not key=value" % number
        if key.strip() in seen:
            return "%s appears twice" % key.strip()
        seen.add(key.strip())
    return None


def load(path, kind=None):
    return parse(read_text(path, kind))


def save(path, data, kind=None):
    path = Path(path)
    lines = ["%s=%s" % (key, str(value).replace("\n", " ")) for key, value in data.items()]
    out = ("\n".join(lines) + "\n").encode("utf-8")
    handle, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + "-")
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(out)
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)
    _remember(kind, out)


def parse_log(text):
    """[(ticket, event, detail)] for each well formed line of a run's log; a bad line is skipped."""
    rows = []
    for line in text.splitlines():
        parts = line.split(",", 2)
        if len(parts) != 3 or not parts[2].strip():
            continue
        event, _, detail = parts[2].strip().partition(" ")
        rows.append((parts[1].strip(), event, detail.strip()))
    return rows


def logged_since_reopen(path, event):
    """Whether event is already in the log with no RESET or BUILD after it (so the same completion repeats)."""
    try:
        lines = Path(path).read_text(encoding="utf-8").splitlines()
    except OSError:
        return False
    for line in reversed(lines):
        name = line.split(",", 2)[-1]
        if name == event:
            return True
        if name.split(" ", 1)[0] in ("RESET", "BUILD"):
            return False
    return False


def log(path, num, event):
    with open(path, "a", encoding="utf-8") as handle:
        handle.write("%s,%s,%s\n" % (time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), num or "-", redaction.text(event)))
