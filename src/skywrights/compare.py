"""The two test comparisons. They run the change's own code, so they belong in the test job, never in the job that
decides. They swap files of the repo, so they run only on GitHub, where the disk is thrown away afterwards.

1. The main branch's tests on the new code. If they fail, something that worked may be broken.
2. The new tests on the main branch's code. If they pass, they don't prove the change."""

import os
import shlex
import signal
import subprocess
import tempfile
from pathlib import Path

from skywrights import weaken
from skywrights.repo import COMMANDS, Problem, settings

OLD = "the main branch's tests fail on the new code"
NEW = "the new tests also pass without the new code"
HUNG = "a test run didn't finish in time"
MINUTES = 30  # for one run of the tests, unless `Test minutes:` says otherwise
MOST_FILES = 10  # new test files that are each run alone
DONE = "both comparisons ran"
TITLE = "skywrights tests"  # the name GitHub shows, and the one the deciding job looks for


def compare(repo, main, say=print):
    """The flags that came up, in the order above."""
    commands = settings(repo.show(main, COMMANDS))
    command, one = commands.get("Test"), commands.get("Test file", "")
    if not command:
        raise Problem(f"{COMMANDS} in the main branch has no `Test:` line")
    minutes = _minutes(commands.get("Test minutes"))
    base = repo.base(main, "HEAD")
    linked = repo.submodules(base, "HEAD")
    changes = [change for change in repo.changes(base, "HEAD") if change[1] not in linked]
    everything = [path for kind, path in changes if not (kind == "D" and _made(repo, path, changes))]
    tests = [path for path in everything if weaken.is_test(path) or weaken.STEER.search(path)]
    code = [path for path in everything if path not in tests]
    new = [path for kind, path in changes if kind != "D" and path in tests]
    flags, hung = [], []

    def passes(swapped, what, run=command):
        """Do the tests pass when these files are what they were in the main branch? None: they didn't finish."""
        say(f"Running {what}: {run}")
        _make(repo, base, swapped)
        try:
            code, out = _run(run, repo.root, minutes)
        finally:
            _make(repo, "HEAD", everything)
        # The bar keeps what the tests print from being read as a message to GitHub.
        say("\n".join("| " + line for line in out.splitlines()[-15:]))
        if code is None:
            say(f"It didn't finish in {minutes} minutes, so it was stopped.")
            hung.append(what)
            return None
        return code == 0

    if tests and passes(tests, "the main branch's tests on the new code") is False:
        if passes(everything, "the main branch's tests on its own code, to be sure"):
            flags.append(OLD)
        else:
            say("The main branch's own tests already fail, so this says nothing about the change.")
    if code and new and "{file}" in one:
        # One file at a time: a new file that can't even load without the new code doesn't hide a weak one.
        weak = [path for path in new[:MOST_FILES] if passes(code, f"{path} on the main branch's code", _one(one, path))]
        if weak:
            say("These new test files also pass without the new code: " + ", ".join(weak))
            flags.append(NEW)
        if len(new) > MOST_FILES:
            say(f"Only the first {MOST_FILES} new test files were run alone.")
    elif code and new and passes(code, "the new tests on the main branch's code"):
        flags.append(NEW)
    if hung:
        flags.append(HUNG)
    return flags


def _one(template, path):
    return template.replace("{file}", shlex.quote(path))


def _minutes(text):
    try:
        return max(1, int((text or "").split()[0]))
    except (ValueError, IndexError):
        return MINUTES


def _run(command, folder, minutes):
    """(exit code, what it printed). The exit code is None when it ran out of time. Everything it started is stopped."""
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")  # else Python can run the file from before the swap
    how = {"stdout": subprocess.PIPE, "stderr": subprocess.STDOUT, "encoding": "utf-8", "errors": "replace"}
    started = subprocess.Popen(command, shell=True, cwd=folder, env=env, start_new_session=True, **how)
    try:
        out, _ = started.communicate(timeout=minutes * 60)
        return started.returncode, out
    except subprocess.TimeoutExpired:
        os.killpg(started.pid, signal.SIGKILL)
        out, _ = started.communicate()
        return None, out


def report(repo):
    """Says what came up, and leaves a note that the deciding job reads."""
    if os.environ.get("GITHUB_EVENT_NAME") != "pull_request":  # an agent can also work in a job, on another event
        raise Problem("this swaps files, so it runs only in a pull request's test job. Here, run your tests yourself")
    main = repo.main()
    if repo.show(main, COMMANDS) is None:
        print(f"Nothing to compare yet: {COMMANDS} isn't in the main branch.")  # the pull request that sets this up
        return
    flags = compare(repo, main)
    for flag in flags:
        print(f"- {flag}. Say why in the pull request, or fix it")
    if not flags:
        print("Nothing came up.")
    for sentence in [*flags, DONE]:
        print(f"::{'warning' if sentence in flags else 'notice'} title={TITLE}::{sentence}")


def _made(repo, path, changes):
    """Is this deleted file a folder now, that the change doesn't fill? Then the job made it, such as `node_modules`."""
    disk = repo.root / path
    return disk.is_dir() and not disk.is_symlink() and not any(other.startswith(path + "/") for _, other in changes)


def _make(repo, commit, paths):
    """Makes these files what they are in that commit. A file that isn't in it goes away."""
    for path in paths:
        _remove(repo, path)
    there = set(repo.git("ls-tree", "-r", "-z", "--name-only", commit).split("\0"))
    with tempfile.TemporaryDirectory() as folder:
        env = dict(os.environ, GIT_INDEX_FILE=str(Path(folder) / "index"))
        repo.git("read-tree", commit, env=env)
        wanted = "\0".join(path for path in paths if path in there)
        repo.git("checkout-index", "-q", "-f", "-z", "--stdin", env=env, input=wanted)


def _remove(repo, path):
    """Removes the file, and the folders that are empty now. A path that goes through a link is another file."""
    file, above = repo.root / path, [repo.root / part for part in Path(path).parents[:-1]]
    if any(folder.is_symlink() or not folder.is_dir() for folder in above):
        return
    if file.is_symlink() or file.is_file():
        file.unlink()
    for folder in above:
        if any(folder.iterdir()):
            break
        folder.rmdir()
