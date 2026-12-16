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


def expand(command, changed, root=None):
    """Match repository-relative names but pass paths relative to the command's working directory.
    Return (command, None) or ("", first unmatched placeholder)."""
    if not has(command):
        return command, None
    from feature_flow.infra import git
    from feature_flow.plan import tickets

    cwd = os.path.realpath(root or ".")
    top = git.toplevel(cwd=cwd) or cwd
    paths = []
    for name in changed or ():
        path = os.path.join(top, name)
        if os.path.exists(path):
            paths.append((name, _quote(os.path.relpath(path, cwd).replace(os.sep, "/"))))
    replacements = {}
    for match in PLACEHOLDER.finditer(command):
        glob = match.group(1)
        args = [arg for name, arg in paths if glob is None or tickets.matches_sensitive(name, [glob])]
        if not args:
            return "", match.group(0)
        replacements[match.group(0)] = " ".join(args)
    return PLACEHOLDER.sub(lambda m: replacements[m.group(0)], command), None


def unmatched(command, changed, root=None):
    """The first placeholder in the command that matches no existing changed path, or None."""
    return expand(command, changed, root)[1]


def fill(command, changed, root=None):
    """Substitute changed files, or return None if any placeholder matches nothing."""
    result, missing = expand(command, changed, root)
    return None if missing else result
