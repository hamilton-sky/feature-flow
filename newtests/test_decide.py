import json
import os
import stat

import pytest

from skywrights import decide as job
from skywrights import review
from skywrights.compare import DONE, NEW, OLD, TITLE
from skywrights.decide import MARK, decide, publish
from skywrights.rules import FIX, NEEDS, PASS, Answer

NAMED = "Export orders\n\nPlan: skywrights/plans/export.md"
WORK = {
    "src/export/csv.py": "def to_csv(rows):\n    return ''\n",
    "tests/export/test_csv.py": "def test_a():\n    assert 2\n",
}
FINE = {"done_when": [{"line": "1", "met": "yes", "proof": "x"}], "questions": [], "problems": []}


class GitHub:
    """Stands in for GitHub's API: one run of ci.yml, its notes, and the comments."""

    def __init__(self, sha, notes=(DONE,), comments=(), **run):
        self.run = {"id": 7, "path": ".github/workflows/ci.yml", "head_sha": sha, "run_number": 1, "run_attempt": 1}
        self.run |= {"status": "completed", "conclusion": "success", "html_url": "https://run"} | run
        self.notes, self.comments, self.sent = notes, list(comments), []

    def __call__(self, path, send=None, method=None):
        if send:
            self.sent.append((path, send, method))
        elif "/actions/runs?" in path:
            return {"workflow_runs": [self.run]}
        elif "/jobs" in path:
            return {"jobs": [{"id": 9}]}
        elif "/annotations" in path:
            return [{"title": TITLE, "message": note} for note in self.notes] + [{"title": "x", "message": OLD}]
        elif "/comments" in path:
            return self.comments
        return None


def run(project, message=NAMED, files=WORK, says=FINE, mode="block", github=None, repo="me/it"):
    project.on_main("mode", {"skywrights/commands.md": f"Test: x\nTest workflow: ci.yml\nMode: {mode}\n"})
    sha = project.commit(message, files)
    pull = {"number": 5, "title": "T", "body": "B", "head": {"sha": sha, "repo": {"full_name": repo}}}
    asked = []

    def ask(who, text, git, commit):
        asked.append(text)
        return (json.dumps(says), "") if isinstance(says, dict) else ("", says)

    word, lines, report = decide(project.repo, "me/it", pull, github or GitHub(sha), ask)
    return word, "\n".join(lines), asked, report


def test_all_three_checkpoints_pass(project):
    word, lines, asked, report = run(project)
    assert (word, len(asked), report) == (PASS, 1, False)
    assert lines == "- Plan: skywrights/plans/export.md\n- Tests: the tests passed\n- Review: nothing serious found"
    assert "A comma in a name" not in asked[0] and "a comma in a name is quoted" in asked[0]


def test_the_reviewer_finds_a_problem(project):
    bug = {"severity": "major", "where": "src/a.py:3", "problem": "It crashes.", "fix": "Check it."}
    word, lines, _, _ = run(project, says=FINE | {"problems": [bug]})
    assert word == FIX
    assert "major: src/a.py:3: It crashes. Check it." in lines


def test_no_answer_from_the_reviewer_is_never_a_pass(project):
    word, lines, _, _ = run(project, says="there's no key for the reviewer")
    assert word == NEEDS and "no key for the reviewer" in lines


def test_a_change_outside_the_plan_gets_no_paid_review(project):
    word, lines, asked, _ = run(project, files={"src/util.py": "x = 1\n"})
    assert (word, asked) == (NEEDS, [])
    assert "change the plan in its own pull request" in lines


def test_report_only_still_reviews_and_says_so(project):
    word, _, asked, report = run(project, files={"src/util.py": "x = 1\n"}, mode="report")
    assert (word, len(asked), report) == (NEEDS, 1, True)


def test_a_plan_alone_needs_no_reviewer(project):
    word, lines, asked, _ = run(project, "Plan", {"skywrights/plans/b.md": "## Files\n- a\n"})
    assert (word, asked) == (PASS, []) and "Review: not needed" in lines


def test_a_pull_request_from_a_stranger_waits_for_you(project):
    word, lines, asked, _ = run(project, repo="stranger/it")
    assert (word, asked) == (NEEDS, []) and "someone else's copy" in lines


def test_flags_from_the_comparisons_become_questions(project):
    project.commit("Small", {"src/util.py": "def one():\n    return 0 + 1\n"})
    sha = project.git("rev-parse", "HEAD")
    pull = {"number": 5, "title": "T", "body": None, "head": {"sha": sha, "repo": {"full_name": "me/it"}}}
    asked = []

    def ask(who, text, git, commit):
        asked.append(text)
        return json.dumps(FINE), ""

    word, lines, _ = decide(project.repo, "me/it", pull, GitHub(sha, notes=(DONE, NEW, "anything else")), ask)
    assert "What do they prove?" in asked[0] and "anything else" not in asked[0]
    assert word == NEEDS and "didn't answer everything" in "\n".join(lines)


@pytest.mark.parametrize("promised", [True, False])
def test_comparisons_that_did_not_run(project, promised):
    project.on_main("ci", {".github/workflows/ci.yml": "run: skywrights check --tests" if promised else "run: pytest"})
    sha = project.commit("Small", {"src/util.py": "def one():\n    return 0 + 1\n"})
    pull = {"number": 5, "title": "T", "body": "", "head": {"sha": sha, "repo": {"full_name": "me/it"}}}
    word, lines, _ = decide(project.repo, "me/it", pull, GitHub(sha, notes=()), lambda *a: (json.dumps(FINE), ""))
    assert word == (NEEDS if promised else PASS)
    assert "comparisons didn't run" in "\n".join(lines)


@pytest.mark.parametrize(
    ("run", "word"),
    [
        ({}, PASS),
        ({"conclusion": "failure"}, FIX),
        ({"conclusion": "cancelled"}, NEEDS),
        ({"status": "in_progress", "conclusion": None}, ""),
        ({"path": ".github/workflows/other.yml"}, NEEDS),
        ({"head_sha": "other"}, NEEDS),
    ],
)
def test_only_githubs_record_of_this_workflow_and_this_commit_counts(run, word):
    assert job.tests("me/it", "abc", ["ci.yml"], GitHub("abc", **run))[0] == word


def test_without_a_named_workflow_you_are_asked():
    assert job.tests("me/it", "abc", [], GitHub("abc"))[0] == NEEDS


@pytest.mark.parametrize(
    ("raw", "word"),
    [
        ("", NEEDS),
        ("{}", NEEDS),
        ("[]", NEEDS),
        (json.dumps(FINE | {"done_when": []}), NEEDS),
        (json.dumps(FINE), PASS),
        (json.dumps(FINE | {"done_when": [{"line": "1", "met": "no", "proof": ""}]}), FIX),
        (json.dumps(FINE | {"done_when": [{"line": "1", "met": "can't tell", "proof": ""}]}), NEEDS),
        (json.dumps(FINE | {"problems": [{"severity": "minor", "where": "", "problem": "", "fix": ""}]}), PASS),
        (json.dumps(FINE | {"questions": [{"question": "", "fine": "no", "why": ""}]}), FIX),
    ],
)
def test_reading_the_reviewers_answer(raw, word):
    assert review.read(raw, Answer())[0] == word


@pytest.mark.parametrize(
    ("word", "report", "state"),
    [
        (PASS, False, "success"),
        (FIX, False, "failure"),
        (NEEDS, False, "failure"),
        (NEEDS, True, "success"),
        ("", False, "pending"),
    ],
)
def test_the_status(word, report, state):
    github = GitHub("abc")
    publish("me/it", {"number": 5, "head": {"sha": "abc"}}, word, ["still running"], report, github)
    path, status, _ = github.sent[0]
    assert (path, status["state"], status["context"]) == ("repos/me/it/statuses/abc", state, "skywrights")
    assert len(github.sent) == (2 if word else 1)


def test_there_is_one_comment_and_it_calls_nobody():
    bot, other = {"login": "github-actions[bot]"}, {"login": "someone"}
    comments = [{"id": 1, "user": other, "body": MARK}, {"id": 2, "user": bot, "body": MARK + " old"}]
    github = GitHub("abc", comments=comments)
    publish("me/it", {"number": 5, "head": {"sha": "abc"}}, FIX, ["- @team look, sk-ant-1234567890"], False, github)
    path, body, method = github.sent[1]
    assert (path, method) == ("repos/me/it/issues/comments/2", "PATCH")
    assert "@team" not in body["body"] and "1234567890" not in body["body"]


def test_the_reviewer_gets_plain_files_only(project, tmp_path_factory):
    (project.folder / "link").symlink_to("/etc/passwd")
    files = {
        "AGENTS.md": "x",
        "src/CLAUDE.md": "x",
        ".claude/settings.json": "{}",
        ".gitattributes": "src/util.py export-ignore\n",
    }
    sha = project.commit("Orders", files)
    folder = tmp_path_factory.mktemp("room") / "code"
    review.unpack(project.repo, sha, folder)
    names = {str(p.relative_to(folder)) for p in folder.rglob("*") if p.is_file() or p.is_symlink()}
    assert "src/util.py" in names and "tests/test_util.py" in names
    assert not names & {"link", "AGENTS.md", "src/CLAUDE.md", ".claude/settings.json"}


@pytest.mark.parametrize("vendor", ["claude", "codex"])
def test_the_reviewer_starts_in_an_empty_room_with_one_key(project, tmp_path_factory, monkeypatch, vendor):
    tools = tmp_path_factory.mktemp("tools")
    show = tools / "seen"
    script = f"""#!/bin/sh
{{ pwd; ls -A; env; echo "$@"; cat; }} > {show}
for a in "$@"; do [ "$last" = -o ] && echo '{json.dumps(FINE)}' > "$a"; last="$a"; done
echo '{json.dumps({"structured_output": FINE})}'
"""
    (tools / vendor).write_text(script)
    (tools / vendor).chmod((tools / vendor).stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", f"{tools}:{os.environ['PATH']}")
    monkeypatch.setenv("GH_TOKEN", "secret-token")
    key = {"claude": "ANTHROPIC_API_KEY", "codex": "CODEX_API_KEY"}[vendor]
    monkeypatch.delenv(key, raising=False)
    monkeypatch.delenv("CLAUDE_CODE_OAUTH_TOKEN", raising=False)
    assert "no key for the reviewer" in review.ask(vendor, "hello", project.repo, "work")[1]
    monkeypatch.setenv(key, "the-key")
    raw, problem = review.ask(f"{vendor} some-model", "hello", project.repo, "work")
    assert (json.loads(raw), problem) == (FINE, "")
    seen = show.read_text()
    assert "\ncode\n" in seen and f"{key}=the-key" in seen and "--model some-model" in seen and seen.endswith("hello")
    assert "secret-token" not in seen
