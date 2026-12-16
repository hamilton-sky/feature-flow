"""Release gate: a release publishes only a commit whose `tests` workflow passed on that exact commit.

    python .github/scripts/release_gate.py <owner/repo> <sha> [--wait-minutes N]

It asks GitHub (through `gh api`) for the runs of tests.yml at <sha> and waits while one is still going. Exit 0 when a
completed run of it passed at <sha>; exit 1 when the newest completed run failed, was cancelled or skipped, when no run
exists for <sha>, when the lookup itself fails, or when the wait runs out. A pull request's run does not count: its
commit is the pull request's merge preview, not this commit."""

import json
import subprocess
import sys
import time

WORKFLOW = "tests.yml"
COUNTED = ("push",)  # the push to main that made this commit


def decide(runs, sha):
    """("pass" | "wait" | "fail", why) for the workflow runs (GitHub's JSON objects) of tests.yml."""
    mine = [r for r in runs if r.get("head_sha") == sha and r.get("event") in COUNTED]
    if not mine:
        return "fail", "no tests run for %s: push it to main first and let the tests finish" % sha[:12]
    # Attempt numbers restart for each workflow run. Compare them only inside the latest run.
    latest = max(mine, key=lambda r: (r.get("created_at") or "", r.get("id") or 0))
    newest = max((r for r in mine if r.get("id") == latest.get("id")), key=lambda r: r.get("run_attempt") or 0)
    if newest.get("status") != "completed":
        return "wait", "the tests of %s are still running" % sha[:12]
    if newest.get("conclusion") == "success":
        return "pass", "the tests passed at %s (run %s)" % (sha[:12], newest.get("id"))
    return "fail", "the newest tests run at %s ended %s (run %s)" % (sha[:12], newest.get("conclusion"),
                                                                     newest.get("id"))


def fetch(repo, sha):
    """The tests.yml runs at sha, or raise RuntimeError when GitHub cannot be asked."""
    result = subprocess.run(["gh", "api", "repos/%s/actions/workflows/%s/runs?head_sha=%s&per_page=100"
                             % (repo, WORKFLOW, sha)], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            universal_newlines=True)
    if result.returncode != 0:
        raise RuntimeError("cannot read the tests runs of %s: %s" % (sha[:12], result.stderr.strip()))
    return json.loads(result.stdout).get("workflow_runs", [])


def main(argv=None, fetch=fetch, sleep=time.sleep, out=print):
    args = list(sys.argv[1:] if argv is None else argv)
    wait = 60
    if "--wait-minutes" in args:
        at = args.index("--wait-minutes")
        wait = int(args[at + 1])
        del args[at:at + 2]
    repo, sha = args
    deadline = time.monotonic() + wait * 60
    while True:
        try:
            verdict, why = decide(fetch(repo, sha), sha)
        except (RuntimeError, ValueError) as err:
            out("release gate: %s" % err)
            return 1
        out("release gate: %s" % why)
        if verdict != "wait":
            return 0 if verdict == "pass" else 1
        if time.monotonic() >= deadline:
            out("release gate: gave up waiting after %d minutes" % wait)
            return 1
        sleep(30)


if __name__ == "__main__":
    sys.exit(main())
