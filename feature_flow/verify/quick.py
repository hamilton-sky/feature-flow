"""Fill the placeholders of a Quick command: {changed} and {changed:GLOB}."""

import os
import re
import shlex
import subprocess

PLACEHOLDER = re.compile(r"\{changed(?::([^{}]*))?\}")


def has(command):
    """True when the command holds a {changed} or {changed:GLOB} placeholder."""
    return PLACEHOLDER.search(command) is not None


def _quote(path):
    return subprocess.list2cmdline([path]) if os.name == "nt" else shlex.quote(path)


def _paths(match, changed, root):
    from feature_flow.plan import tickets  # here, so the gate script stays quick to load
    glob = match.group(1)
    return [p for p in changed or ()
            if os.path.exists(os.path.join(root or "", p)) and (glob is None or tickets.matches_sensitive(p, [glob]))]


def unmatched(command, changed, root=None):
    """The first placeholder in the command that matches no existing changed path, or None."""
    for match in PLACEHOLDER.finditer(command):
        if not _paths(match, changed, root):
            return match.group(0)
    return None


def fill(command, changed, root=None):
    """The command with each placeholder replaced by the changed paths that exist under root (None: the working
    folder), space separated and quoted for the host shell. A command with no placeholder comes back unchanged;
    None when a placeholder matches nothing (changed may be None: nothing known)."""
    if not has(command) or unmatched(command, changed, root) is not None:
        return None if has(command) else command
    return PLACEHOLDER.sub(lambda m: " ".join(_quote(p) for p in _paths(m, changed, root)), command)
