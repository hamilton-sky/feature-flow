"""The two test comparisons. This runs the project's own test command, so it belongs on your computer or in the
test job, never in the job that decides.

1. The main branch's tests on the new code. If they fail, something that worked may be broken.
2. The new tests on the main branch's code. If they pass, they don't prove the change.

The tests need the project's real folder, so files are swapped there and put back. A list of them is kept in `.git`
while that lasts. If this is killed, the next `skywrights check` puts them back first."""

import json
import os
import shutil
import signal
import subprocess
import tempfile
from pathlib import Path

from skywrights import weaken
from skywrights.repo import COMMANDS, Problem, settings

OLD = "the main branch's tests fail on the new code"
NEW = "the new tests also pass without the new code"
DONE = "both comparisons ran"
TITLE = "skywrights tests"  # the name GitHub shows, and the one the deciding job looks for


def compare(repo, main, say=print):
    """The flags that came up, in the order above."""
    put_back(repo, say)
    command = settings(repo.show(main, COMMANDS)).get("Test")
    if not command:
        raise Problem(f"{COMMANDS} in the main branch has no `Test:` line")
    base = repo.base(main, "HEAD")
    linked = repo.submodules(base, "HEAD")
    changes = [change for change in repo.changes(base, "HEAD") if change[1] not in linked]
    _safe(repo, changes)
    tests = [c for c in changes if weaken.is_test(c[1]) or weaken.STEER.search(c[1])]
    code = [c for c in changes if c not in tests]
    flags = []

    def passes(swapped, what):
        say(f"Running {what}: {command}")
        try:
            _swap(repo, base, swapped)
            done, out = _run(command, repo.root)
        finally:
            put_back(repo, say)
        # The bar keeps what the tests print from being read as a message to GitHub.
        say("\n".join("| " + line for line in out.splitlines()[-15:]))
        return done == 0

    say("Don't edit files while this runs. It swaps some of them, and puts them back.")
    if tests and not passes(tests, "the main branch's tests on the new code"):
        if passes(changes, "the main branch's tests on its own code, to be sure"):
            flags.append(OLD)
        else:
            say("The main branch's own tests already fail, so this says nothing about the change.")
    if code and any(kind != "D" for kind, _ in tests) and passes(code, "the new tests on the main branch's code"):
        flags.append(NEW)
    return flags


def report(repo):
    """Says what came up. On GitHub it also leaves a note that the deciding job reads."""
    main = repo.main()
    if repo.show(main, COMMANDS) is None:
        print(f"Nothing to compare yet: {COMMANDS} isn't in the main branch.")  # the pull request that sets this up
        return
    flags = compare(repo, main)
    for flag in flags:
        print(f"- {flag}. Say why in the pull request, or fix it")
    if not flags:
        print("Nothing came up.")
    if os.environ.get("GITHUB_ACTIONS"):
        for sentence in [*flags, DONE]:
            print(f"::{'warning' if sentence in flags else 'notice'} title={TITLE}::{sentence}")


def _safe(repo, changes):
    """Stops when swapping could lose something that Git doesn't have."""
    if open_work := repo.git("-c", "core.quotePath=false", "status", "--porcelain").splitlines():
        some = ", ".join(line[3:] for line in open_work[:5])
        raise Problem(f"commit your changes first, or remove these files: {some}. This swaps files and puts them back")
    # A lower case letter or an S: Git was told not to look at this file, so it can differ without anyone knowing.
    flagged = {
        line[2:] for line in repo.git("ls-files", "-v", "-z").split("\0") if line[:1].islower() or line[:1] == "S"
    }
    for kind, path in changes:
        if path in flagged or (kind == "D" and (os.path.islink(repo.root / path) or (repo.root / path).is_file())):
            raise Problem(f"{path} is on your disk, but Git doesn't have this version. Move it out of the repo first")


def _swap(repo, base, changes):
    """Makes these files what they were in the main branch."""
    state = {"process": os.getpid(), "commit": repo.commit("HEAD"), "changes": changes, "seen": {}}
    _list(repo).write_text(json.dumps(state), "utf-8")
    for kind, path in changes:
        if kind == "A":
            _remove(repo, path)
    _write(repo, base, [path for kind, path in changes if kind != "A"])
    state["seen"] = {path: _stamp(repo, path) for _, path in changes}
    _list(repo).write_text(json.dumps(state), "utf-8")


def put_back(repo, say=print):
    """Undoes a swap, also one that an earlier run left behind. A file that changed since then is kept aside."""
    file = _list(repo)
    try:
        state = json.loads(file.read_text("utf-8"))
    except (OSError, ValueError):
        return
    if state["process"] != os.getpid():
        if _runs(state["process"]):
            raise Problem("`skywrights check --tests` is running in this folder. Wait until it's done")
        say("An earlier `skywrights check --tests` was stopped halfway. Putting your files back first.")
    kept = file.with_name("skywrights-kept")
    for _, path in state["changes"]:
        if (repo.root / path).is_file() and _stamp(repo, path) != state["seen"].get(path):
            (kept / path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(repo.root / path, kept / path, follow_symlinks=False)
            say(f"{path} was changed during the run. That version is now in {kept / path}")
    for kind, path in state["changes"]:
        if kind == "D":
            _remove(repo, path)
    _write(repo, state["commit"], [path for kind, path in state["changes"] if kind != "D"])
    file.unlink()


def _list(repo):
    return repo.root / repo.git("rev-parse", "--git-path", "skywrights-swapped").strip()


def _write(repo, commit, paths):
    """Writes these files as they are in that commit. The real index isn't touched, so no other Git is in the way."""
    for path in paths:
        if (repo.root / path).is_dir() and not (repo.root / path).is_symlink():
            raise Problem(f"{path} is a folder with files that Git doesn't have. Move it out of the repo first")
    with tempfile.TemporaryDirectory() as folder:
        env = dict(os.environ, GIT_INDEX_FILE=str(Path(folder) / "index"))
        repo.git("read-tree", commit, env=env)
        repo.git("checkout-index", "-q", "-f", "-z", "--stdin", env=env, input="\0".join(paths))


def _remove(repo, path):
    """Removes the file, and the folders that are empty now."""
    file = repo.root / path
    if file.is_symlink() or not file.is_dir():
        file.unlink(missing_ok=True)
    for folder in file.parents:
        if folder == repo.root or not folder.is_dir() or any(folder.iterdir()):
            break
        folder.rmdir()


def _stamp(repo, path):
    try:
        found = (repo.root / path).lstat()
        return [found.st_mtime_ns, found.st_size]
    except OSError:
        return None


def _runs(process):
    try:
        os.kill(process, 0)
    except ProcessLookupError:
        return False
    except OSError:
        pass
    return True


def _run(command, folder):
    """(exit code, output) of the tests. If this program is told to stop, the tests stop too."""

    def stop(number, _):
        raise SystemExit(128 + number)

    before = {number: signal.signal(number, stop) for number in (signal.SIGTERM, signal.SIGHUP)}
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    how = {"stdout": subprocess.PIPE, "stderr": subprocess.STDOUT, "encoding": "utf-8", "errors": "replace"}
    tests = subprocess.Popen(command, shell=True, cwd=folder, env=env, start_new_session=True, **how)
    try:
        out, _ = tests.communicate()
        return tests.returncode, out
    except BaseException:
        os.killpg(tests.pid, signal.SIGKILL)
        tests.wait()
        raise
    finally:
        for number, old in before.items():
            signal.signal(number, old)
