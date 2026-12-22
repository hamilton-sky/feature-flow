"""The conductor's own proof of a ticket: the check block in its Done when."""

import hashlib
import os
import re
import tempfile
import time
from pathlib import Path
from dataclasses import dataclass

from skywrights.verify import execution, gate
from skywrights.infra import git, proc, redaction

FENCE = "```"
OPEN = FENCE + "check"


@dataclass(frozen=True)
class Check:
    """One `$ <command>`: exit is an int or "nonzero"; prints holds the substrings the output must contain;
    needs names what the check needs that a host may not have (network, a model), or is ""."""
    command: str
    exit: object = 0
    prints: tuple = ()
    needs: str = ""


class ParseError(ValueError):
    """A check block the parser cannot read. The message quotes the line."""


class Inconclusive(ValueError):
    """A check did not supply conclusive execution evidence."""


def _done_when(text):
    """The lines from the `## Done when` line up to the next line starting with `## `."""
    lines = [line[:-1] if line.endswith("\r") else line for line in text.split("\n")]
    out = None
    for line in lines:
        if out is None:
            if line.startswith("## Done when"):
                out = []
            continue
        if line.startswith("## "):
            break
        out.append(line)
    return out or []


def checks_in(text):
    """The checks of every ```check block in the ticket's Done when, in order."""
    checks = []
    fence = None  # None outside a fence, else the line that opened it
    current = None  # [command, exit, prints, exit_seen, needs] of the check being read

    def finish():
        if current is not None:
            checks.append(Check(current[0], current[1], tuple(current[2]), current[4]))

    for line in _done_when(text):
        if fence is None:
            if line.startswith(FENCE):
                fence = line
            continue
        if line == FENCE:
            if fence == OPEN:
                finish()
                current = None
            fence = None
            continue
        if fence != OPEN:
            continue
        if line.strip() == "" or line.startswith("#"):
            continue
        if line.startswith("$ ") and line[2:].strip():
            finish()
            current = [line[2:].strip(), 0, [], False, ""]
            continue
        word = line.split(" ", 1)[0]
        if word in ("exit", "prints", "needs") and current is None:
            raise ParseError("check block: %r comes before the first `$ <command>` line" % line)
        if word == "exit":
            value = line[len("exit "):].strip() if line.startswith("exit ") else ""
            if current[3]:
                raise ParseError("check block: %r is a second exit line for %r" % (line, current[0]))
            if value == "nonzero":
                current[1] = "nonzero"
            elif re.fullmatch(r"[0-9]+", value):
                current[1] = int(value)
            else:
                raise ParseError("check block: %r needs a whole number or `nonzero`" % line)
            current[3] = True
            continue
        if word == "prints" and line.startswith("prints ") and line[len("prints "):]:
            current[2].append(line[len("prints "):])
            continue
        if word == "needs" and line[len("needs "):].strip():
            current[4] = " ".join(line[len("needs "):].split())
            continue
        raise ParseError("check block: cannot read %r (expected `$ <command>`, `exit <N>`, "
                         "`exit nonzero`, `prints <text>`, `needs <what>`, `#` or a blank line)" % line)
    if fence == OPEN:
        raise ParseError("check block: %r is never closed by a %s line" % (fence, FENCE))
    return checks


def _wanted(check):
    want = "exit nonzero" if check.exit == "nonzero" else "exit %d" % check.exit
    return want + "".join(" and output containing %r" % text for text in check.prints)


def run_checks(checks, timeout, deferred=None, cwd=None):
    """Run every check (none is skipped after a failure) in the repo top of cwd (None: the working folder), or in
    cwd itself outside a repo. timeout is minutes, a float is fine, 0 for none.
    Returns (ok, report); the report names each failing command, what was wanted, what happened and the
    last lines of its output. A failing check with a `needs` line is not a failure: it is appended to
    deferred (a list) as (check, what happened), when deferred is given."""
    top = git.toplevel(cwd=cwd)
    return _run_checks(checks, timeout, [], deferred, str(top) if top is not None else cwd)


def _run_checks(checks, timeout, failures, deferred, where):
    for check in checks:
        with tempfile.TemporaryFile() as log:
            args, use_shell = gate.shell(check.command)
            code, timed_out = proc.run(args, use_shell, log, timeout, cwd=where)
            log.seek(0)
            output = log.read().decode("utf-8", "replace").replace("\r\n", "\n")
        if timed_out:
            got = "timed out after %s minutes" % format(timeout, "g")
        else:
            if reason := execution.problem(output, success=code == 0):
                raise Inconclusive(reason)
            code_ok = code != 0 if check.exit == "nonzero" else code == check.exit
            if code_ok and all(text in output for text in check.prints):
                continue
            got = "exit %d" % code
        if check.needs and deferred is not None:
            deferred.append((check, got))
            continue
        failures.append("$ %s\n  wanted: %s\n  got: %s\n  the last lines of its output:\n%s"
                        % (redaction.text(check.command), redaction.text(_wanted(check)), got,
                           gate.tail(redaction.text(output))))
    return not failures, "\n".join(failures)


class GitError(RuntimeError):
    """A git call of the test-first check failed. The message names the git error and what to undo by hand."""


def wants_test_first(text):
    """True when the ticket's header lines (before its first `## ` heading) say `Test first: yes`."""
    for line in text.split("\n"):
        if line.startswith("## "):
            break
        if re.match(r"^Test first:[ \t]*yes\b", line, re.IGNORECASE):
            return True
    return False


def review_mode(text):
    """`full` when the ticket's header lines (before its first `## ` heading) say `Review: full`, else `auto`."""
    for line in text.split("\n"):
        if line.startswith("## "):
            break
        if re.match(r"^Review:[ \t]*full\b", line, re.IGNORECASE):
            return "full"
    return "auto"


def acceptance_line(text):
    """The command of the ticket's `Acceptance:` header line (before its first `## ` heading), backticks and a
    leading `$ ` dropped, else "": the acceptance tests of the spec stories this ticket completes."""
    for line in text.split("\n"):
        if line.startswith("## "):
            break
        match = re.match(r"^Acceptance:[ \t]*(.*)$", line)
        if match:
            value = match.group(1).strip()
            if len(value) > 1 and value.startswith("`") and value.endswith("`") and "`" not in value[1:-1]:
                value = value[1:-1].strip()
            if value.startswith("$ "):
                value = value[2:].strip()
            if value.startswith("<") or "`" in value:  # the template's placeholder, or a command it cannot read
                return ""
            return "" if value in ("", "—", "-", "none") else value
    return ""


def declared_level(text):
    """1, 2 or 3 from the ticket's `Level:` header line (before its first `## ` heading), else 0 (none)."""
    for line in text.split("\n"):
        if line.startswith("## "):
            break
        match = re.match(r"^Level:[ \t]*([123])\b", line)
        if match:
            return int(match.group(1))
    return 0


def repo_relative(path, cwd=None):
    """path as a posix path relative to the repository root (git's own spelling), when it is inside it. A relative
    path is read under cwd (None: the working folder)."""
    top = git.toplevel(cwd=cwd)
    path = Path(path)
    if top is not None:
        try:
            path = (path if path.is_absolute() else Path(cwd or Path.cwd()) / path).resolve().relative_to(top.resolve())
        except (ValueError, OSError):
            pass
    return path.as_posix()


_RUNNER_ERROR = re.compile(r"command not found|is not recognized as an internal or external command"
                           r"|can't open file|no tests (?:ran|collected|found)|error during collection"
                           r"|error collecting |error at setup|setup failed|no module named\b|module not found|cannot find module", re.I)
_ASSERTION = re.compile(r"^(?:AssertionError(?: \[ERR_ASSERTION\])?(?::|\r?$)|E[ \t]+(?:assert |AssertionError\b)|--- FAIL: Test"
                        r"|FAILED \(failures=[1-9]\d*\)|test result: FAILED\.)", re.M)


def _diagnostic(sha, code, output, duration, category):
    clean = "".join(ch for ch in redaction.diagnostic(output)
                    if ch in "\n\t" or ch.isprintable())
    tail = gate.tail(redaction.diagnostic(clean), 8)[-1200:].rstrip()
    tail = "\n".join("    " + line for line in tail.splitlines())
    return "%s (%s, exit %s, %.2fs)%s" % (
        sha[:10], category, code if code is not None else "unavailable", duration,
        "\n" + tail if tail else "")


def test_commit(feature, num, cwd=None, depth=1000):
    """The newest commit on HEAD's first-parent line (within depth) whose subject is the build guide's
    `test(<feature>): NN failing test`, or None. Only a pointer for `resume`."""
    pattern = re.compile(r"^test\(%s\):\s*%s\b.*failing test" % (re.escape(feature), re.escape(num)), re.IGNORECASE)
    out = git._git("log", "--first-parent", "-n", str(depth), "--format=%H %s", check=False, cwd=cwd).stdout
    for line in out.splitlines():
        sha, _, subject = line.partition(" ")
        if pattern.search(subject):
            return sha
    return None


def red_run(command, timeout, *, cwd=None, required=False):
    """Run command once, in place, at HEAD (the red test commit). Returns (kind, category, detail). kind is
    "assertion" when the failure shows an assertion, "unclassified" for a plain failing exit that the green
    control must confirm after the fix, and "" when the run cannot show a failing test. category and detail
    say what happened, with a bounded, redacted output tail."""
    head = git.head(cwd=cwd)
    began = time.monotonic()
    with tempfile.TemporaryFile() as log:
        args, use_shell = gate.shell(command)
        try:
            code, timed_out = proc.run(args, use_shell, log, timeout, cwd=cwd)
        except OSError as err:
            category = "runner launch failure"
            return "", category, _diagnostic(head, None, str(err), time.monotonic() - began, category)
        log.seek(0)
        evidence, issue = execution.replay_lines(
            (line.decode("utf-8", "replace") for line in log), success=code == 0, required=required)
        log.seek(max(0, log.seek(0, os.SEEK_END) - 65536))
        output = log.read().decode("utf-8", "replace")
    if timed_out:
        code, issue = None, ""
    if code is None:
        category = "timed out after %s minutes" % format(timeout, "g")
    elif code < 0 or code >= 126 or _RUNNER_ERROR.search(output):
        category = "setup or runner failure"
    elif issue:
        category = issue
    elif code == 0:
        category = "passed"
    else:
        category = "assertion failure" if evidence or _ASSERTION.search(output) else "unclassified failure"
    detail = _diagnostic(head, code, output, time.monotonic() - began, category)
    if git.head(cwd=cwd) != head or git.changes(cwd=cwd):
        return "", "changed the checkout", "the test command changed HEAD or the working tree"
    if category == "assertion failure":
        return "assertion", category, detail
    if category == "unclassified failure" and not required:
        return "unclassified", category, detail
    return "", category, detail


def tests_digest(revision, paths, cwd=None):
    """One digest of the blob ids and modes the paths have at revision (a missing path counts as missing)."""
    listing = git._git("ls-tree", "-r", "-z", "--full-tree", revision, "--", *sorted(paths), cwd=cwd).stdout
    return hashlib.sha256(listing.encode("utf-8", "surrogateescape")).hexdigest()


def current_green(command, timeout, *, cwd=None, required=False):
    """Run the current Test command before reusing historical red evidence."""
    head = git.head(cwd=cwd)
    began = time.monotonic()
    with tempfile.TemporaryFile() as log:
        args, use_shell = gate.shell(command)
        try:
            code, timed_out = proc.run(args, use_shell, log, timeout, cwd=cwd)
        except OSError as err:
            return False, _diagnostic(head, None, str(err), time.monotonic() - began, "runner launch failure")
        log.seek(0)
        issue = execution.problem_lines((line.decode("utf-8", "replace") for line in log), success=code == 0,
                                        required=required)
        log.seek(max(0, log.seek(0, os.SEEK_END) - 65536))
        output = log.read().decode("utf-8", "replace")
    if git.head(cwd=cwd) != head or git.changes(cwd=cwd):
        return False, "the current Test command changed HEAD or the working tree"
    if not timed_out and code == 0 and not issue:
        return True, ""
    category = "timeout" if timed_out else issue or "failed green run"
    return False, _diagnostic(head, code, output, time.monotonic() - began, category)
