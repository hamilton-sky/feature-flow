"""The few questions the check asks Git, and the repo's own `skywrights/commands.md`."""

import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

COMMANDS = "skywrights/commands.md"
PICTURE = re.compile(r"(?i)\.(png|jpe?g|gif|ico|webp|avif|woff2?|ttf|otf|pdf)$")


class Problem(Exception):
    """Something the person has to hear in one plain sentence."""


class Repo:
    def __init__(self, folder="."):
        self.root = Path(folder).resolve()
        top = self.git("rev-parse", "--show-toplevel", check=False)
        if not top:
            raise Problem("this folder isn't inside a Git repo")
        self.root = Path(top.strip())

    def run(self, *args, **more):
        if "input" in more:
            more["input"] = more["input"].encode("utf-8", "surrogateescape")
        done = subprocess.run(["git", *args], cwd=self.root, capture_output=True, **more)
        # Not `encoding=`: that also turns a lone \r into a new line, and then a change could write its own headers.
        done.stdout, done.stderr = (part.decode("utf-8", "surrogateescape") for part in (done.stdout, done.stderr))
        return done

    def git(self, *args, check=True, **more):
        """What git printed. A failed call is a Problem, or "" with check=False."""
        done = self.run(*args, **more)
        if done.returncode and check:
            raise Problem(f"git {args[0]} failed: {done.stderr.strip()[-300:]}")
        return "" if done.returncode else done.stdout

    def commit(self, name):
        return self.git("rev-parse", "--verify", "-q", name + "^{commit}", check=False).strip()

    def main(self):
        """The newest main branch this clone knows. The rules and the plans are always read from there."""
        if os.environ.get("GITHUB_ACTIONS"):
            # Only GitHub knows which branch it is. Anyone who can push can make a branch that is called main.
            try:
                event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text("utf-8"))
                wanted = ["refs/remotes/origin/" + event["repository"]["default_branch"]]
            except (OSError, ValueError, KeyError, TypeError):
                raise Problem("GitHub's event file doesn't say which branch is the main one") from None
        else:
            wanted = [self.git("symbolic-ref", "-q", "refs/remotes/origin/HEAD", check=False).strip()]
            wanted += [f"refs/{place}/{name}" for place in ("remotes/origin", "heads") for name in ("main", "master")]
        for name in wanted:
            if name and self.commit(name):
                return name
        raise Problem(
            "can't find the main branch. Run `git fetch origin`, then `git remote set-head origin --auto`. "
            "In a workflow, set `fetch-depth: 0` for the checkout. A repo without a remote needs a commit on `main`"
        )

    def base(self, main, commit):
        """Where the change left the main branch."""
        found = self.git("merge-base", main, commit, check=False).strip()
        if not found and self.git("rev-parse", "--is-shallow-repository").strip() == "true":
            raise Problem(
                "this clone has only the newest commits. Run `git fetch --unshallow`, or set `fetch-depth: 0`"
            )
        if not found:
            raise Problem("this branch has no commit yet, or none in common with the main branch")
        return found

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

    def moves(self, old, new, like="100%"):
        """{old path: new path} of the files that only moved, or changed a little if like is lower."""
        parts = self.git("diff", "--name-status", "-z", "-M" + like, "--diff-filter=R", old, new).split("\0")
        return dict(zip(parts[1::3], parts[2::3]))

    def submodules(self, old, new):
        """The changed entries that are, or were, a link to a commit of another repo."""
        parts = self.git("diff", "--raw", "-z", "--no-renames", old, new).split("\0")
        return [path for modes, path in zip(parts[::2], parts[1::2]) if "160000" in modes[1:].split(" ")[:2]]

    def unseen(self, old, new):
        """The changed files whose content the change as text doesn't show: programs, submodules, hidden ones."""
        counts = self.git("diff", "--numstat", "-z", "--no-renames", old, new).split("\0")
        found = [count.split("\t", 2)[2] for count in counts if count.startswith("-")]
        found += self.submodules(old, new)
        return [path for path in found if not PICTURE.search(path)]

    def diff(self, *what):
        """The change as text. A picture and a file that Git takes for a program show up as a name only."""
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
    return [plain(name) for name in re.split(r"[,\s]+", (value or "").replace("`", "")) if name]


def plain(name):
    """`./src/a.py` and `/src/a.py` are `src/a.py`. Every name starts at the top of the repo."""
    return name.strip().removeprefix("./").lstrip("/")


def workflows(commands):
    """The file names after `Test workflow:`, also when somebody wrote the whole path."""
    return [name.rsplit("/", 1)[-1] for name in names(commands.get("Test workflow"))]
