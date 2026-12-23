"""The few questions the check asks Git, and the repo's own `skywrights/commands.md`."""

import os
import re
import subprocess
import tempfile
from pathlib import Path

COMMANDS = "skywrights/commands.md"


class Problem(Exception):
    """Something the person has to hear in one plain sentence."""


class Repo:
    def __init__(self, folder="."):
        self.root = Path(folder).resolve()
        top = self.git("rev-parse", "--show-toplevel", check=False)
        if not top:
            raise Problem("this folder isn't inside a Git repo")
        self.root = Path(top.strip())

    def run(self, *args, env=None):
        return subprocess.run(
            ["git", *args], cwd=self.root, capture_output=True, encoding="utf-8", errors="surrogateescape", env=env
        )

    def git(self, *args, check=True, env=None):
        """What git printed. A failed call is a Problem, or "" with check=False."""
        done = self.run(*args, env=env)
        if done.returncode and check:
            raise Problem(f"git {args[0]} failed: {done.stderr.strip()[-300:]}")
        return "" if done.returncode else done.stdout

    def commit(self, name):
        return self.git("rev-parse", "--verify", "-q", name + "^{commit}", check=False).strip()

    def main(self):
        """The newest main branch this clone knows. The rules and the plans are always read from there."""
        named = self.git("symbolic-ref", "-q", "refs/remotes/origin/HEAD", check=False).strip()
        for name in (
            named,
            "refs/remotes/origin/main",
            "refs/remotes/origin/master",
            "refs/heads/main",
            "refs/heads/master",
        ):
            if name and self.commit(name):
                return name
        raise Problem("can't find the main branch. Run `git fetch origin`")

    def show(self, commit, path):
        """The text of one file in one commit, or None."""
        done = self.run("show", f"{commit}:{path}")
        return None if done.returncode else done.stdout

    def working_tree(self):
        """Everything as it is on disk now, new files included, as a Git tree. The real index isn't touched."""
        with tempfile.TemporaryDirectory() as folder:
            env = dict(os.environ, GIT_INDEX_FILE=str(Path(folder) / "index"))
            self.git("read-tree", "HEAD", env=env)
            self.git("add", "-A", ":/", env=env)
            return self.git("write-tree", env=env).strip()

    def changes(self, old, new):
        """[(A, M, D or T, path)]. A move is one D and one A."""
        parts = iter(self.git("diff", "--name-status", "-z", "--no-renames", old, new).split("\0"))
        return [(kind, path) for kind, path in zip(parts, parts)]

    def diff(self, *what):
        """The change as text. Settings of the repo can't hide a part of it."""
        return self.git("diff", "--no-color", "--no-ext-diff", "--no-textconv", "--no-renames", *what)


def settings(text):
    """The `Name: value` lines of commands.md. A value in <angle brackets> isn't filled in yet."""
    found = {}
    for name, value in re.findall(r"(?m)^([A-Z][A-Za-z ]*):[ \t]*(.*?)[ \t]*\r?$", text or ""):
        value = value[1:-1] if len(value) > 1 and value[0] == value[-1] == "`" else value
        if value and not value.startswith("<"):
            found.setdefault(name, value)
    return found


def names(value):
    """A list of files, folders or patterns, split at commas and spaces."""
    return [name.removeprefix("./") for name in re.split(r"[,\s]+", (value or "").replace("`", "")) if name]
