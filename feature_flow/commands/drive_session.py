"""What lets a shell or a CI job run drive with no session around it: the session file and the time limit.

`.feature-flow/state/session-<feature>` (mode 0600) holds the latest TRUST digest and the session token as two
`NAME=value` lines, plus HANDOFF=1 when the next run must take ownership. drive writes it after every conductor call when it was started with --start or --from-state, or
with FLOW_UNATTENDED=1, so the next drive, maybe on a fresh runner with the state folder restored, reads it with
--from-state. It is the same secret the handoff file's Resume line already holds; keep it out of logs and artifacts.

FLOW_DRIVE_MINUTES=<n> makes drive hand back with WAKE time once n minutes have passed, between steps, so a job's
own time limit never cuts a conductor call in half (that leaves a step only a person can recover).
"""

import os
import tempfile
from pathlib import Path

from feature_flow.infra.runner import SESSION_VARIABLES

NAMES = tuple(reversed(SESSION_VARIABLES))


class Refused(Exception):
    """The session file cannot be used: the reason, for a usage error."""


def path(state_dir, feature):
    return Path(state_dir) / ("session-%s" % feature)


def write(state_dir, feature, digest, token, handoff=False):
    state_dir = Path(state_dir)
    state_dir.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(dir=str(state_dir), prefix=".session-", suffix=".tmp")  # mode 0600
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as out:
            out.write("FLOW_TRUST=%s\nFLOW_SESSION=%s\n" % (digest, token))
            if handoff:
                out.write("HANDOFF=1\n")
        os.replace(name, str(path(state_dir, feature)))
    except BaseException:
        if os.path.exists(name):
            os.unlink(name)
        raise


def read(state_dir, feature):
    """{FLOW_TRUST, FLOW_SESSION} from the session file; Refused when it is missing, a link, not the user's own,
    readable by others, or incomplete."""
    found = path(state_dir, feature)
    if found.is_symlink():
        raise Refused("%s is a link: the session file must be a plain file" % found)
    try:
        info = found.stat()
    except OSError:
        raise Refused("no session file %s: start drive with --start, or restore .feature-flow/state/ from the last "
                      "job" % found)
    if os.name != "nt" and (info.st_uid != os.getuid() or info.st_mode & 0o077):
        raise Refused("%s must be yours and private (chmod 600 %s)" % (found, found))
    values = {}
    for line in found.read_text(encoding="utf-8").splitlines():
        if line == "HANDOFF=1":
            values["HANDOFF"] = "1"
        key, equals, value = line.partition("=")
        if equals and key in NAMES and value.strip():
            values[key] = value.strip()
    missing = [name for name in NAMES if name not in values]
    if missing:
        raise Refused("%s has no %s" % (found, " or ".join(missing)))
    return values


def minutes(environ):
    """FLOW_DRIVE_MINUTES as seconds, or None when unset or 0; ValueError names a bad value."""
    value = (environ.get("FLOW_DRIVE_MINUTES") or "").strip()
    if not value:
        return None
    if not value.isascii() or not value.isdigit():
        raise ValueError("FLOW_DRIVE_MINUTES must be a whole number of minutes (0 for no limit), not %r" % value)
    return int(value) * 60 or None
