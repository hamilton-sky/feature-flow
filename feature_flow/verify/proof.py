"""The conductor's own proof of a ticket: the check block in its Done when."""

import os
import re
import shutil
import stat
import tempfile
import time
from pathlib import Path
from dataclasses import dataclass

from feature_flow.verify import execution, floorguard, gate, quick
from feature_flow.infra import git, proc, redaction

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


RECOVER = ("If the test and the code are in one commit (or the test commit sits on top of code that is already "
           "there), recover: revert that commit, commit the test files alone, then restore the production "
           "files in a later commit (git checkout <the old commit> -- <paths>). Do not rewrite history.")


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


def _candidates(base, plan_dir, cwd=None, *, plan_revision=None):
    """Only accept test changes before any implementation, using the project's approved test patterns."""
    prefix = repo_relative(plan_dir, cwd=cwd).rstrip("/") + "/"
    try:
        patterns = floorguard.test_patterns(plan_revision or base, prefix + "commands.md", cwd)
    except ValueError as err:
        raise GitError(str(err)) from err
    found = []
    for sha in git._git("rev-list", "--reverse", "--first-parent", "%s..HEAD" % base, cwd=cwd).stdout.split():
        paths = [p for p in git.changed_paths(sha + "^", sha, cwd) if not p.startswith(prefix)]
        if not paths or not all(map(patterns.is_test, paths)):
            continue
        total = git.changed_paths(base, sha, cwd)
        if all(p.startswith(prefix) or patterns.is_test(p) for p in total):
            found.append(sha)
    return found


def _top_ignored(top, *, nested=False):
    """The top-level names under top that git ignores (a dependency folder such as node_modules or .venv, a local
    folder), without the `.git` entry."""
    out = git._git("ls-files", "--others", "--ignored", "--exclude-standard", "--directory", "-z",
                   check=False, cwd=top).stdout.split("\0")
    # An ignored child (such as new_module/__pycache__/) does not make its parent a dependency.
    # Linking the parent would expose later implementation files to the earlier test-only commit.
    roots = (entry.rstrip("/") for entry in out)
    return sorted({name for name in roots if name and (nested or "/" not in name) and name != ".git"})


def _copy_dependencies(top, tree):
    """Use private copies of known dependency roots. Never link writable state into the live checkout."""
    def skip_links(folder, names):
        # A symlink or Windows junction anywhere inside a dependency can point back to live files.
        return [name for name in names if linked(Path(folder) / name)]

    def linked(path):
        return path.is_symlink() or bool(getattr(path.lstat(), "st_file_attributes", 0)
                                         & stat.FILE_ATTRIBUTE_REPARSE_POINT)

    for name in _top_ignored(top, nested=True):
        if Path(name).name not in {".venv", "venv", "node_modules", "deps", "vendor"}:
            continue
        # A historical tree may have links where today's checkout has directories.
        # Only copy into parents already present in both revisions, without crossing a link.
        if any(not (root / parent).is_dir() or linked(root / parent)
               for root in (Path(top), Path(tree)) for parent in reversed(Path(name).parents)):
            continue
        source, target = Path(top) / name, Path(tree) / name
        if target.exists() or target.is_symlink() or not source.is_dir() or linked(source):
            continue
        try:
            shutil.copytree(source, target, ignore=skip_links)
        except OSError as err:
            raise GitError("cannot isolate %s for the historical test: %s" % (name, err)) from err


def _drop_worktree(top, tree):
    """Only remove the temporary tree created by this test."""
    git._git("worktree", "remove", "--force", str(tree), check=False, cwd=top)
    if Path(tree).exists():
        shutil.rmtree(str(tree), ignore_errors=True)


def _replay(top, sha, test_command, timeout, relative=".", *, required=False):
    """Run in a fresh worktree with private dependencies. Keep a bounded diagnostic tail."""
    tree = Path(tempfile.mkdtemp(prefix="feature-flow-red-"))
    tree.rmdir()  # git worktree add makes the folder itself
    try:
        try:
            git._git("worktree", "add", "-q", "--detach", str(tree), sha, cwd=top)
        except RuntimeError as err:
            raise GitError("cannot make a worktree at %s for the red run: %s" % (sha[:10], err))
        # Validate tracked links before copying dependencies or running the historical command.
        for entry in git._git("ls-files", "--stage", "-z", cwd=tree).stdout.split("\0"):
            if entry.startswith("120000 "):
                link = tree / entry.split("\t", 1)[1]
                try:
                    target = link.resolve(strict=True)
                except (RuntimeError, OSError):
                    return None, "historical link cannot be resolved", False, "isolation failure"
                if not target.is_relative_to(tree.resolve()):
                    return None, "historical link points outside the replay worktree", False, "isolation failure"
        _copy_dependencies(top, tree)
        work = tree / relative
        if not work.is_dir() or work.resolve() != tree.resolve() / relative:
            return None, "historical working directory is missing or redirected", False, "isolation failure"
        with tempfile.TemporaryFile() as log:
            args, use_shell = gate.shell(test_command)
            try:
                code, timed_out = proc.run(args, use_shell, log, timeout, cwd=str(work))
            except OSError as err:
                return None, str(err), False, "runner launch failure"
            log.seek(0)
            evidence, issue = execution.replay_lines(
                (line.decode("utf-8", "replace") for line in log), success=code == 0, required=required)
            log.seek(max(0, log.seek(0, os.SEEK_END) - 65536))
            return (None if timed_out else code, log.read().decode("utf-8", "replace"),
                    evidence, "" if timed_out else issue)
    finally:
        _drop_worktree(top, tree)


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


def _red(sha, test_command, timeout, remember, cwd=None, *, baseline=None, inconclusive=None, plan_prefix=None,
         required=False):
    """A failed replay is evidence only when the runner worked. For custom checks without a recognizable
    assertion, test_first supplies a baseline so the same isolated command must also demonstrate a pass."""
    found = git.toplevel(cwd=cwd)
    top = str(found) if found is not None else (cwd or os.getcwd())
    result = git._git("symbolic-ref", "-q", "--short", "HEAD", check=False, cwd=cwd)
    value = result.stdout.strip() if result.returncode == 0 and result.stdout.strip() else git.head(cwd=cwd)
    relative = Path(cwd or os.getcwd()).resolve().relative_to(Path(top).resolve())

    def replay(revision):
        began = time.monotonic()
        code, output, evidence, issue = _replay(top, revision, test_command, timeout, relative, required=required)
        if code is None:
            category = issue or ("timed out after %s minutes" % format(timeout, "g"))
        elif code < 0 or code >= 126 or _RUNNER_ERROR.search(output):
            category = "setup or runner failure"
        elif issue:
            category = issue
        elif code == 0:
            category = "passed"
        else:
            category = ("assertion failure" if evidence or _ASSERTION.search(output)
                        else "unclassified failure")
        return code, output, category, _diagnostic(revision, code, output, time.monotonic() - began, category)

    def passed(revision):
        _, _, category, detail = replay(revision)
        if category != "passed" and inconclusive is not None:
            inconclusive.append(detail)
        return category == "passed"

    remember(value)
    try:
        code, output, category, detail = replay(sha)
        if code != 0 and inconclusive is not None:
            inconclusive.append(detail)
        if category not in ("assertion failure", "unclassified failure"):
            return False
        assertion = category == "assertion failure"
        if required and not assertion:
            return False
        if baseline is None:
            return assertion or code == 1
        head = git.head(cwd=top)
        changed = {p for p in git.changed_paths(sha, head, top)
                   if not plan_prefix or not p.startswith(plan_prefix)}
        original = git.changed_paths(sha + "^", sha, top)
        if changed and changed.isdisjoint(original):
            if assertion or passed(head):
                return True
            # A story can still be red at HEAD. Silent checks can use a green baseline.
            if not output.strip() and passed(baseline):
                return True
        return False
    finally:
        remember("")


def _repo_of(plan_dir):
    """The top of the repo an absolute plan_dir is in, as a str; None for a relative one (the working folder)."""
    path = Path(plan_dir)
    if not path.is_absolute() or not path.is_dir():
        return None
    top = git.toplevel(cwd=str(path))
    return str(top) if top is not None else None


def test_commit(feature, num, cwd=None, depth=1000):
    """The newest commit on HEAD's first-parent line (within depth) whose subject is the build guide's
    `test(<feature>): NN failing test`, or None. Only a pointer for people and for `resume`: the red run still
    proves the commit failed."""
    pattern = re.compile(r"^test\(%s\):\s*%s\b.*failing test" % (re.escape(feature), re.escape(num)), re.IGNORECASE)
    out = git._git("log", "--first-parent", "-n", str(depth), "--format=%H %s", check=False, cwd=cwd).stdout
    for line in out.splitlines():
        sha, _, subject = line.partition(" ")
        if pattern.search(subject):
            return sha
    return None


SKIPPED = "every candidate commit was skipped: the Quick command named no file there"


def quick_filler(command, plan_dir, *, cwd=None):
    """fill for test_first: a function from a commit's sha to the Quick command filled with the files that commit
    changed outside the plan folder, None when a placeholder matches nothing."""
    cwd = cwd or _repo_of(plan_dir)
    prefix = repo_relative(plan_dir, cwd=cwd).rstrip("/") + "/"

    def fill(sha):
        names = [p for p in git.changed_paths(sha + "^", sha, cwd) if not p.startswith(prefix)]
        return quick.fill(command, names, root=cwd)
    return fill


def test_first(base, test_command, plan_dir, timeout, remember, fill=None, *, plan_revision=None, cwd=None, on_red=None,
               required=False):
    """Prove a test-only commit between base and HEAD fails the Test command. Returns (ok, text): the note
    for the reviewer, or the send-back finding. remember(value) records the branch (or sha) to go back to
    while HEAD is detached, and "" once it is back. Raises GitError when git cannot switch. An absolute plan_dir
    names the repo too: the check runs in the repo it is in; a relative one is read in the working folder.
    fill, when given, maps a candidate's sha to the command to run there (None: not run); when no candidate
    ran, the text is SKIPPED."""
    cwd = cwd or _repo_of(plan_dir)
    found = _candidates(base, plan_dir, cwd, plan_revision=plan_revision)
    if not found:
        return False, ("no commit between base and HEAD changes only test files. Commit the failing test "
                       "alone first, then the code. A test commit does not count when earlier commits already changed "
                       "production files. "
                       + RECOVER)
    plan_prefix = repo_relative(plan_dir, cwd=cwd).rstrip("/") + "/"
    ran = 0
    inconclusive = []
    for sha in found:
        command = fill(sha) if fill is not None else test_command
        if command is None:
            continue
        ran += 1
        if _red(sha, command, timeout, remember, cwd, baseline=base, inconclusive=inconclusive,
                plan_prefix=plan_prefix, required=required):
            if on_red is not None:
                on_red(sha, command)
            return True, "the conductor saw %s fail the Test command before the code" % sha[:10]
    if inconclusive:
        return False, ("inconclusive test-first proof at %s. Check the Test command, discovery and isolated "
                       "dependencies. A missing runner or setup failure cannot prove a failing test."
                       % "\n".join(inconclusive[-4:]))
    if fill is not None and not ran:
        return False, SKIPPED
    return False, ("the test-only commit(s) %s: the Test command passes without the production change (or timed "
                   "out after %s minutes), so it does not show a failing test before the code. Write a test that "
                   "fails without the production change. %s"
                   % (", ".join(sha[:10] for sha in found), format(timeout, "g"), RECOVER))


def unchanged_tests(red, plan_dir, cwd=None):
    """The red commit's test entries retain their original blob identities and modes at HEAD."""
    prefix = repo_relative(plan_dir, cwd=cwd).rstrip("/") + "/"
    paths = {path for path in git.changed_paths(red + "^", red, cwd)
             if not path.startswith(prefix)}
    return bool(paths) and paths.isdisjoint(git.changed_paths(red, "HEAD", cwd))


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
