"""The two test comparisons. This runs the project's own test command, so it belongs on your computer or in the
test job, never in the job that decides.

1. The main branch's tests on the new code. If they fail, something that worked may be broken.
2. The new tests on the main branch's code. If they pass, they don't prove the change."""

import os
import subprocess

from skywrights import weaken
from skywrights.repo import COMMANDS, Problem, settings

OLD = "the main branch's tests fail on the new code"
NEW = "the new tests also pass without the new code"
DONE = "both comparisons ran"
OUTPUT = {"stdout": subprocess.PIPE, "stderr": subprocess.STDOUT, "encoding": "utf-8", "errors": "replace"}
TITLE = "skywrights tests"  # the name GitHub shows, and the one the deciding job looks for


def compare(repo, main, say=print):
    """The flags that came up, in the order above."""
    command = settings(repo.show(main, COMMANDS)).get("Test")
    if not command:
        raise Problem(f"{COMMANDS} in the main branch has no `Test:` line")
    if repo.git("status", "--porcelain"):
        raise Problem("commit your changes first. This swaps files for a moment, then puts them back")
    base = repo.git("merge-base", main, "HEAD").strip()
    changes = repo.changes(base, "HEAD")
    tests = [c for c in changes if weaken.is_test(c[1]) or weaken.STEER.search(c[1])]
    code = [c for c in changes if c not in tests]
    flags = []

    def passes(swapped, what):
        say(f"Running {what}: {command}")
        try:
            _put_back(repo, base, swapped)
            env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
            done = subprocess.run(command, shell=True, cwd=repo.root, env=env, **OUTPUT)
            # The bar keeps what the tests print from being read as a message to GitHub.
            say("\n".join("| " + line for line in done.stdout.splitlines()[-15:]))
            return done.returncode == 0
        finally:
            repo.git("reset", "-q", "--hard", "HEAD")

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
    flags = compare(repo, repo.main())
    for flag in flags:
        print(f"- {flag}. Say why in the pull request, or fix it")
    if not flags:
        print("Nothing came up.")
    if os.environ.get("GITHUB_ACTIONS"):
        for sentence in [*flags, DONE]:
            print(f"::{'warning' if sentence in flags else 'notice'} title={TITLE}::{sentence}")


def _put_back(repo, base, changes):
    """Make these files what they were in the main branch."""
    for kind, path in changes:
        if kind == "A":
            (repo.root / path).unlink()
    old = [":(top,literal)" + path for kind, path in changes if kind != "A"]
    if old:
        repo.git("checkout", "-q", base, "--", *old)
