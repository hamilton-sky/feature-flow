"""The test-first order of a build: a red call writes the failing test, the engine runs it once in place, and
only then does the fix call write the code. The check after the fix proves the red commit is still there and its
test files did not change."""

import json
from pathlib import Path

from skywrights.conductor.errors import Stop
from skywrights.infra import git
from skywrights.plan import commands
from skywrights.verify import floorguard, proof, quick

KEY = "testfirst_red_"
STATE = ("red", "red_retry")
REDO = ("Put it right: amend the commit, or commit a correction, so that everything since %s changes only test "
        "files and the test fails.")


def _folder(c):
    return getattr(c, "folder", None)


def _at(c, path):
    return Path(_folder(c) or ".") / path


def _ledger(c):
    return getattr(c, "all", c.st)


def _document(c):
    return commands.optional(_at(c, c.commands))


def _required(c, document):
    return _ledger(c).get("test_evidence") == "required" or document.value("Test evidence").strip() == "required"


def wants(c):
    """True when the engine checks test first for this build: the ticket says `Test first: yes`, the gate is on,
    the build is no batch, and commands.md has a Test command."""
    return bool(c.gate_on and not c.get("batch") and proof.wants_test_first(c.ticket_at_base())
                and _document(c).value("Test"))


def recorded(c):
    """The red record of this ticket, or None when it is missing or not in the current format."""
    try:
        data = json.loads(_ledger(c).get(KEY + c.get("num")) or "")
        ok = (isinstance(data, dict) and isinstance(data["red"], str) and isinstance(data["digest"], str)
              and isinstance(data["tests"], list) and isinstance(data["control"], str))
    except (ValueError, KeyError):
        return None
    return data if ok else None


def red_due(c):
    """The red call is due until a recorded red commit is in the history."""
    record = recorded(c)
    return wants(c) and not (record and git.is_ancestor(record["red"], "HEAD", cwd=_folder(c)))


def begin(c):
    """At each build hand-out: say whether this call is the red call."""
    if red_due(c):
        c.st["red"] = "1"
    elif c.get("red"):
        forget(c)


def forget(c):
    for key in STATE:
        c.st.root.pop(c.st.key(key), None)


def note(c):
    """What the builder is told on top of the build guide: the red call, or the fix call after it."""
    if c.get("red") == "1":
        return ("Test first, red call. Write and commit only the failing test(s), in test files, with nothing else in "
                "the commit. Do not touch the code under test and do not change the ticket's Status. Stop after "
                "the commit: the conductor runs the test, and it must fail. The fix call follows.")
    record = recorded(c) if wants(c) else None
    if record:
        return ("Test first, fix call. The red commit is %s (test files: %s). Make that test pass. Do not change "
                "the test files; the conductor refuses the ticket if they change after the red commit."
                % (record["red"][:10], ", ".join(record["tests"])))
    return ""


def own_commits(start, prefix, cwd=None):
    """How many commits since start change something outside the plan folder (its status and findings are no work)."""
    return git._git("rev-list", "--count", "%s..HEAD" % start, "--", ":/", ":(top,exclude)%s" % prefix,
                    cwd=cwd).stdout.strip()


def accept_red(c):
    """Check the red call's commit, run its test once in place, and record it. "" when accepted, else the finding."""
    cwd = _folder(c)
    document = _document(c)
    if not git.is_clean(cwd=cwd):
        return "the red call left uncommitted changes. Commit only the failing test and leave nothing else."
    start, head = c.get("base"), git.head(cwd=cwd)
    redo = REDO % start[:10]
    prefix = proof.repo_relative(_at(c, c.plan), cwd=cwd).rstrip("/") + "/"
    count = own_commits(start, prefix, cwd)
    if not c.get("red_retry") and count != "1":
        return "the red call must make one new commit on top of %s, and it made %s. %s" % (start[:10], count, redo)
    paths = [p for p in git.changed_paths(start, head, cwd) if not p.startswith(prefix)]
    if not paths:
        return "the red call changed no test file since %s. Commit the failing test. %s" % (start[:10], redo)
    try:
        patterns = floorguard.test_patterns(c.get("plan_sha") or c.get("base"), prefix + "commands.md", cwd)
    except ValueError as err:
        raise Stop("test first check of %s: %s" % (c.ticket_name(), err))
    other = [p for p in paths if not patterns.is_test(p)]
    if other:
        return ("the red commit changes files that are not test files: %s. The red call writes only the failing "
                "test. %s" % (", ".join(other[:8]), redo))
    test, filled = document.value("Test"), None
    fast = document.value("Quick")
    if fast and quick.has(fast):
        filled = quick.fill(fast, paths, root=cwd)
    command = filled or test
    kind, category, detail = proof.red_run(command, c.gate_timeout, cwd=cwd, required=_required(c, document))
    if not kind:
        if category == "passed":
            return ("the test passes at the red commit %s, so it shows no failing test before the code. %s\n%s"
                    % (head[:10], redo, detail))
        return ("inconclusive test-first proof at %s. Check the test command, test discovery and dependencies. A "
                "missing runner or setup failure cannot prove a failing test." % detail)
    _ledger(c)[KEY + c.get("num")] = json.dumps({
        "red": head, "tests": sorted(paths), "digest": proof.tests_digest(head, paths, cwd),
        "control": command if kind == "unclassified" else "", "via": "Quick" if filled else "Test"})
    c.save()
    c.log("TESTFIRST-RED " + head[:10])
    return ""


class TestFirst:
    """The check after the fix, for a `Test first: yes` ticket: the engine's recorded red commit is still in the
    history, its test files are as they were, and a red that showed only a failing exit now passes."""

    def run(self, c):
        ticket = c.ticket_at_base()
        if not proof.wants_test_first(ticket):
            return None, "", []
        document = _document(c)
        if not document.value("Test"):
            c.log("TESTFIRST-SKIP")
            return None, "", ["the conductor did not check test first: commands.md has no Test command"]
        cwd = _folder(c)
        record = recorded(c)
        if record is None:
            return self.fail(c, "no red commit was recorded for this ticket, so the failing test was never seen "
                                "before the code")
        if not git.is_ancestor(record["red"], "HEAD", cwd=cwd):
            return self.fail(c, "the red commit %s is no longer in the history. Keep it: add the code in later "
                                "commits and do not rewrite it" % record["red"][:10])
        if proof.tests_digest("HEAD", record["tests"], cwd) != record["digest"]:
            return self.fail(c, "test files of the red commit %s changed after it: %s. Restore them with `git "
                                "checkout %s -- <file>` and fix the code instead"
                             % (record["red"][:10], ", ".join(record["tests"]), record["red"][:10]))
        if record["control"]:
            ok, detail = proof.current_green(record["control"], c.gate_timeout, cwd=cwd,
                                             required=_required(c, document))
            if not ok:
                c.log("TESTFIRST-GREEN-FAIL")
                return "test first", detail, []
        c.log("TESTFIRST-PASS")
        return None, "", ["the conductor saw %s fail the %s command before the code"
                          % (record["red"][:10], record.get("via", "Test"))]

    @staticmethod
    def fail(c, text):
        c.log("TESTFIRST-FAIL")
        return "test first", text, []
