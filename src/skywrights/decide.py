"""The job that decides, on GitHub. It starts after the repo's own tests, from the main branch, and it never runs the
change. It reads Git and GitHub's own record, starts the reviewer, and puts one status and one comment on the pull
request."""

import json
import os
import re
import subprocess
import time
from itertools import takewhile
from urllib.parse import urlencode

from skywrights import compare, review
from skywrights.repo import COMMANDS, Problem, Repo, settings, workflows
from skywrights.rules import FIX, LOCK, NEEDS, PASS, Answer, look

MARK = "<!-- skywrights -->"
ASKS = {
    compare.OLD: "The main branch's tests fail on the new code. Does the plan ask for that change in behavior?",
    compare.NEW: "The new tests also pass without the change. What do they prove?",
    compare.HUNG: "A test run didn't finish in time. Can a test wait forever? Does each have a time limit?",
}
FOUND = {PASS: "nothing serious found", FIX: "found something to fix", NEEDS: "couldn't tell everything"}
LONG = 20_000  # letters of the changes in lock files that the reviewer still gets to read
CHANGE_PLAN = (
    "If a file has to be in the plan: change the plan in its own pull request, merge it, then update this branch "
    "from the main branch."
)


def github(path, send=None, method=None):
    command = ["gh", "api", path] + (["--input", "-"] if send else []) + (["--method", method] if method else [])
    text = json.dumps(send) if send else None
    for wait in (0,) if send else (0, 2, 8):  # asking again does no harm, sending twice does
        time.sleep(wait)
        done = subprocess.run(command, input=text, capture_output=True, encoding="utf-8", errors="replace")
        if not done.returncode:
            break
    if done.returncode:
        raise Problem("GitHub didn't answer: " + review.hide(done.stderr.strip()[-200:]))
    return json.loads(done.stdout or "null")


def mode(commands):
    """(does it only report, what is wrong with the line)"""
    word = commands.get("Mode", "report").split()[0].lower()
    return word == "report", "" if word in ("report", "block") else f"`Mode: {word}` isn't known. Use report or block"


def only_for(text, branch):
    """Does this workflow run only for pull requests into this branch? If not, the agent can open a second pull request
    from the same commit into a branch where the tests are easier, and that result would count here too."""
    lines = [kept for line in (text or "").splitlines() if (kept := re.sub(r"(^|\s)#.*", "", line).rstrip())]
    for number, line in enumerate(lines, 1):
        if start := re.match(r"""(\s*)["']?pull_request["']?:\s*(\{.*)?$""", line):
            inside = start[2] or "\n".join(takewhile(lambda line: line.startswith(start[1] + " "), lines[number:]))
            found = re.search(r"""(?m)(?:^\s*|[{,]\s*)["']?branches["']?:(.*(?:\n\s*-.*)*)""", inside)
            named = re.findall(r"[^\s,\[\]{}'\"-][^\s,\[\]{}'\"]*", found[1]) if found else []
            return named == [branch]
    return False


def tests(repo, sha, files, call=github):
    """(word, what GitHub's record says, flags). The word is "" while the tests still run. The flags are None when the
    two comparisons didn't run."""
    if not files:
        return NEEDS, f"{COMMANDS} has no `Test workflow:` line", None
    runs = call(f"repos/{repo}/actions/runs?head_sha={sha}&event=pull_request&per_page=100")["workflow_runs"]
    flags = None
    for name in files:
        mine = [r for r in runs if r["path"].split("@")[0] == f".github/workflows/{name}" and r["head_sha"] == sha]
        run = max(mine, key=lambda r: (r["run_number"], r["run_attempt"]), default=None)
        if not run:
            return NEEDS, f"{name} didn't run for this commit", None
        ended = run["conclusion"]
        if run["status"] != "completed":
            return "", f"{name} is still running", None
        if ended != "success":
            return FIX if ended == "failure" else NEEDS, f"{name} ended as {ended}: {run['html_url']}", None
        for job in call(f"repos/{repo}/actions/runs/{run['id']}/jobs?per_page=100")["jobs"]:
            notes = call(f"repos/{repo}/check-runs/{job['id']}/annotations?per_page=100")
            said = {n["message"] for n in notes if n["title"] == compare.TITLE}
            # Only these fixed sentences are taken over. The rest of what a test job prints is the change's own word.
            if compare.DONE in said:
                flags = (flags or []) + [flag for flag in ASKS if flag in said]
    return PASS, "the tests passed", flags


def decide(git, repo, pull, call=github, ask=review.ask):
    """(word, lines for the comment, report only) for one open pull request. The word is "" while it has to wait."""
    main, sha = git.main(), pull["head"]["sha"]
    commands = settings(git.show(main, COMMANDS))
    report, wrong = mode(commands)
    if (pull["head"]["repo"] or {}).get("full_name") != repo:
        answer = Answer(needs=["it comes from someone else's copy of the repo, so no review was started"])
        return NEEDS, _lines(answer), report
    if not git.commit(sha):
        return "", ["a newer commit replaced this one"], report

    answer, files = look(git, main, sha), workflows(commands)
    word, said, flags = tests(repo, sha, files, call)
    if not word:
        return "", [said], report
    if wrong:
        answer.needs.append(wrong)
    texts, branch = [git.show(main, f".github/workflows/{name}") or "" for name in files], main.split("/", 3)[-1]
    if not all(only_for(text, branch) for text in texts):
        (answer.notes if report else answer.needs).append(
            f"the test workflow has to run only for pull requests into {branch}. Under `pull_request:`, add "
            f"the line `branches: [{branch}]`"
        )
    if word != PASS:
        (answer.fix if word == FIX else answer.needs).append(said)
    elif flags is None:
        promised = any("check --tests" in text for text in texts)
        (answer.needs if promised else answer.notes).append("the two test comparisons didn't run")
    else:
        answer.ask += [(ASKS[flag], []) for flag in flags]

    reviewed, found, asked = "**not done**, because of the points below", [], answer.ask
    if answer.free:
        reviewed = "not needed"
    elif word == PASS and (report or answer.word == PASS):
        verdict, found, problem = _review(git, main, pull, answer, said, commands.get("Reviewer", "claude"), ask)
        reviewed, asked = ("not finished, see below", answer.ask) if problem else (FOUND[verdict], [])
        if problem:
            reviewed = "**not done**, see below"
            answer.needs.append("the review: " + problem)
        elif verdict == FIX:
            answer.fix.append("the reviewer found a problem. See below")
        elif verdict == NEEDS:
            answer.needs.append("the reviewer couldn't tell. See below")
    head = [
        "- Plan: " + (answer.plan or "none"),
        "- Tests: " + (said if word == PASS else "see below"),
        "- Review: " + reviewed,
    ]
    return answer.word, head + _lines(answer, found, asked), report


def _review(git, main, pull, answer, said, reviewer, ask):
    """(word, what the reviewer said, why there is no whole answer)"""
    sha = pull["head"]["sha"]
    base = git.base(main, sha)
    locks, room = [], LONG
    for path in [path for _, path in git.changes(base, sha) if LOCK.search(path)]:
        size = len(git.diff(base, sha, "--", ":(top,literal)" + path))
        if size > room:
            locks.append(path)
        else:
            room -= size
    diff = git.diff("--unified=10", base, sha, "--", ":/", *(f":(top,exclude,literal){path}" for path in locks))
    diff += "".join(f"\n{path} changed too. It's too long to show here. Look in `code/{path}`." for path in locks)
    if len(diff) > review.MOST:
        return NEEDS, [], "the change is too big for one reviewer. Split it"
    author = "\n\n".join([pull["title"], pull["body"] or "", git.git("log", "--format=%B", f"{main}..{sha}")])
    raw, problem = ask(reviewer, review.prompt(answer, author, diff, said), git, sha)
    if problem:
        return NEEDS, [], problem
    return review.read(raw, answer)


def _lines(answer, found=(), asked=()):
    lines = []
    for title, items in (
        ("Only you can settle this", answer.needs),
        ("To fix", answer.fix),
        ("What the reviewer said", found),
        ("Nobody answered these yet", [f"{question} {review.some(places)}".strip() for question, places in asked]),
        ("Good to know", answer.notes),
    ):
        if items:
            lines += ["", f"**{title}**", *("- " + " ".join(item.split()) for item in items[:30])]
    return lines + (["", CHANGE_PLAN] if any("plan" in need for need in answer.needs) else [])


def _unreviewed(lines):
    """Said on the status too, because nobody reads a comment when the status is green."""
    return ", NOT REVIEWED" if any(line.startswith("- Review: **not done**") for line in lines) else ""


def publish(repo, pull, word, lines, report, call=github):
    """One status that a rule can require, and one comment that is replaced each time."""
    server, run = os.environ.get("GITHUB_SERVER_URL", "https://github.com"), os.environ.get("GITHUB_RUN_ID", "")
    status = {
        "state": "pending" if not word else "success" if report or word == PASS else "failure",
        "context": "skywrights",
        "description": (("report only: " if report and word else "") + (word or lines[0]) + _unreviewed(lines))[:140],
        "target_url": f"{server}/{repo}/actions/runs/{run}",
    }
    call(f"repos/{repo}/statuses/{pull['head']['sha']}", status)
    if not word:
        return
    # An @name written by the change or the reviewer must not call anyone, and a `<!--` must not hide a line.
    text = re.sub("[@<]", "\\g<0>\u200b", review.hide("\n".join(lines)))
    mode = " (report only, nothing is blocked)" if report else ""
    body = {"body": f"{MARK}\n**Skywrights: {word}**{mode}\n\n{text}"[:60000]}
    where = f"repos/{repo}/issues/{pull['number']}/comments"
    for comment in call(where + "?per_page=100"):
        if comment["user"]["login"] == "github-actions[bot]" and comment["body"].startswith(MARK):
            call(f"repos/{repo}/issues/comments/{comment['id']}", body, "PATCH")
            return
    call(where, body)


def main(folder="."):
    """Reads the event GitHub started this job with. Exit code 0 means the job did its work, whatever the answer was."""
    with open(os.environ["GITHUB_EVENT_PATH"], encoding="utf-8") as file:
        event = json.load(file)
    run, repo = event["workflow_run"], event["repository"]["full_name"]
    owner = (run.get("head_repository") or {}).get("owner", {}).get("login", "")
    asked = {"state": "open", "base": event["repository"]["default_branch"], "head": f"{owner}:{run['head_branch']}"}
    pulls = github(f"repos/{repo}/pulls?{urlencode(asked)}")
    pull = next((p for p in pulls if p["head"]["sha"] == run["head_sha"]), None)
    if not pull:
        print("No open pull request to the main branch has this commit. Nothing to do.")
        return 0
    report = False
    try:
        git = Repo(folder)
        report, _ = mode(settings(git.show(git.main(), COMMANDS)))
        word, lines, report = decide(git, repo, pull)
    except Exception as problem:
        # Without an answer, a required status would wait forever.
        said = str(problem) if isinstance(problem, Problem) else type(problem).__name__ + ", see the log of this job"
        publish(repo, pull, NEEDS, [f"the check itself stopped: {said}"], report)
        raise
    publish(repo, pull, word, lines, report)
    print("\n".join(["Skywrights: " + (word or "waiting"), *lines]))
    return 0
