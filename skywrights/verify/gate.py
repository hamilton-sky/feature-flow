"""The gate.

usage: python3 scripts/gate.py <feature>
runs Build, Test, Lint, Typecheck and Security from the resolved commands.md in that order,
then each `Check <path>:` command, and stops at the first one that fails. A `Check <path>:` line (`Check web/: npm
run e2e`) runs only for a build that changed a path it names (a folder ends with /, a * glob crosses folders);
run by hand, every one runs. empty values and placeholders in angle brackets are skipped.
the commands run from the current directory and must exit non zero on failure.
exit 0 everything passed or nothing to run, 1 a command failed, 2 invalid or inconclusive verification.

Each attempt log in .skywrights/state/gate-attempts/ can be read while it runs and stays until removed by hand.
The conductor stores lane attempts in its main worktree. .skywrights/state/gate-<feature>.log in the worktree
running the gate names the latest attempt. The gate names its log, says how long each command took, and prints a
"still running" line every minute. Outside a git worktree, it uses a temporary file.

Text is str (UTF-8 with errors="surrogateescape", so any byte comes back out unchanged).
"""

import os
import sys
import tempfile
import time
from pathlib import Path
from typing import NamedTuple, Optional

from skywrights.infra import envvars, proc, redaction
from skywrights.plan import commands
from skywrights.verify import execution

KEYS = ("Build", "Test", "Lint", "Typecheck", "Security")
TAIL = 40
DEFAULT_TIMEOUT = 30
EVERY = 60  # seconds between the "still running" lines


def shell(cmd):
    """How to run a command from commands.md: bash -o pipefail -c on Linux and macOS, the system shell (cmd.exe)
    on Windows, where `bash` on PATH may be the Windows Subsystem for Linux stub and git-bash is not
    a requirement. Returns (args, use_shell) for subprocess."""
    if sys.platform == "win32":
        return cmd, True
    return ["bash", "-o", "pipefail", "-c", cmd], False


class Outcome(NamedTuple):
    key: str
    command: str
    code: Optional[int]
    timed_out: bool
    seconds: float
    inconclusive: str = ""


def command(path, key):
    try:
        return commands.read(path).raw(key)
    except OSError:
        return ""


def path_checks(path):
    try:
        return commands.read(path).checks
    except OSError:
        return []


def tail(text, n=TAIL):
    """The last n lines of text (a last line without a newline counts)."""
    if not text:
        return ""
    if text.endswith("\n"):
        return "\n".join(text[:-1].split("\n")[-n:]) + "\n"
    return "\n".join(text.split("\n")[-n:])


def clock(seconds):
    """Seconds as `42s` or `4m12s`."""
    seconds = int(round(seconds))
    return "%dm%02ds" % (seconds // 60, seconds % 60) if seconds >= 60 else "%ds" % seconds


def log_path(feature, cwd=None):
    """The gate's log for feature, .skywrights/state/gate-<feature>.log at the top of the git worktree that holds
    cwd (None: the working folder), the folder made with its ignore rule; None outside a git worktree or when the
    folder cannot be made."""
    from skywrights.infra import git, state  # here, so scripts/gate.py stays quick to load
    if not state.plain_feature(feature):
        return None
    try:
        top = git.toplevel(cwd)
        if top is None:
            return None
        folder = Path(top) / state.STATE_DIR
        if any(path.is_symlink() for path in (folder.parent, folder, folder / ".gitignore")):
            return None
        return state.state_dir(top) / ("gate-%s.log" % feature)
    except OSError:
        return None


def _publish_latest(attempt, latest):
    """Replace the latest name atomically, leaving any earlier open log descriptors intact."""
    with tempfile.TemporaryDirectory(dir=latest.parent, prefix=".gate-link-") as staging:
        link = Path(staging) / "log"
        try:
            os.link(attempt, link)
        except OSError:
            # This works across volumes and on filesystems with symbolic links only.
            link.symlink_to(attempt)
        os.replace(link, latest)


def _open_log(feature, cwd, archive_cwd):
    latest = log_path(feature, cwd)
    archive = log_path(feature, archive_cwd) if archive_cwd is not None else latest
    for location in dict.fromkeys((archive, latest)):
        if location is None:
            continue
        attempts = location.parent / "gate-attempts"
        folder = attempts / (location.name + ".d")
        try:
            if attempts.is_symlink() or folder.is_symlink():
                continue
            folder.mkdir(parents=True, exist_ok=True)
            handle, name = tempfile.mkstemp(dir=folder, suffix=".log")
        except OSError:
            continue
        attempt = Path(name)
        log = os.fdopen(handle, "w+b")
        if latest is not None:
            try:
                _publish_latest(attempt, latest)
            except OSError:
                latest = None  # the unique, live log is still readable
        return latest, attempt, log
    return None, None, tempfile.TemporaryFile()


def timeout_minutes(document=None):
    """The gate's limit in minutes (default 30, 0 for none): commands.md's `Gate timeout:` line, which the
    private channel's gate_timeout overrides. Raises ValueError naming the setting."""
    value = envvars.get("gate_timeout", "") or (document.value("Gate timeout") if document is not None else "")
    try:
        return int(value) if value.strip() else DEFAULT_TIMEOUT
    except ValueError:
        raise ValueError("commands.md's Gate timeout: line must be a whole number of minutes, not %s" % value)


def run(feature, out, err, timeout=None, quick=False, cwd=None, changed=None, progress=None, timings=None,
        every=EVERY, announce=False, *, archive_cwd=None, outcomes=None, document=None, base=None, require_evidence=False):
    """Run the gate for feature. out and err take text. timeout is minutes (a float is fine), 0 for none;
    None reads commands.md's Gate timeout: line. With quick, a usable Quick: value runs in the place of Test (its {changed} placeholders are filled from changed;
    when one matches nothing, legacy plans skip Quick and project gates fall back to Test). cwd is the folder
    commands.md is read under and the commands run in, None for the working folder. changed is the paths the build
    changed, which pick the `Check <path>:` commands to run; None runs them all. progress, when given, takes a
    "still running" line every `every` seconds while a command runs, and with announce also each command as it
    starts (for a caller whose out is read only at the end). timings, when given, is a list that gets a
    (name, seconds) pair for each command that ran, the failed one included. archive_cwd optionally selects the
    worktree holding the attempt history while cwd still selects the latest log. outcomes, when supplied,
    receives one Outcome for each command actually executed. An explicit document pins the project configuration
    for direct verification, which always requires an executed test. Returns the exit code."""
    if not feature:
        err("usage: python3 scripts/gate.py <feature>\n")
        return 2
    strict = document is not None
    if document is None:
        root = Path(cwd or ".")
        folder = Path(envvars.get("dir") or "plans") / feature
        path = root / commands.resolve(folder, root)
        strict = path.absolute() == commands.project(root).absolute()
        if strict or not path.is_file():
            from skywrights.infra import git
            if commands.nested_project(git.toplevel(root), folder, root):
                err("gate: run from the repository root to use .skywrights/commands.md\n")
                return 2
        try:
            document = commands.read(path)
        except FileNotFoundError:
            if strict:
                err("gate: project commands.md is missing\n")
                return 2
            out("gate: no commands.md for " + feature + ", nothing to run\n")
            return 0
        except OSError as problem:
            err("gate: cannot read %s: %s\n" % (path, problem))
            return 2
    if document.errors:
        for problem in document.errors:
            err("gate: %s\n" % problem)
        return 2
    if timeout is None:
        try:
            timeout = timeout_minutes(document)
        except ValueError as problem:
            err("gate: %s\n" % problem)
            return 2
    require_evidence = require_evidence or document.value("Test evidence").strip() == "required"
    from skywrights.plan import tickets
    from skywrights.verify import quick as quickfill
    quick_cmd, skipped = quickfill.expand(document.value("Quick") if quick else "", changed, cwd)
    if skipped is not None:
        out("gate: Quick skipped: no changed file matches %s\n" % skipped)
    if (strict or require_evidence) and not (quick_cmd.strip() or document.value("Test").strip()):
        err("gate: project verification requires a runnable Test or matching Quick command\n")
        return 2
    todo = []
    for key in KEYS:
        if key == "Test" and skipped is not None and not (strict or require_evidence):
            continue
        if key == "Test" and quick_cmd.strip():
            todo.append(("Quick", quick_cmd))
        elif document.value(key):
            todo.append((key, document.value(key)))
    for pattern, cmd in document.checks:
        if changed is None or any(tickets.matches_sensitive(p, [pattern]) for p in changed):
            todo.append(("Check " + pattern, cmd))
    if not todo:
        out("gate: no commands defined, nothing to run\n")
        return 0
    environment = None
    if strict and base:
        environment = dict(os.environ)
        envvars.put("check_base", base, environment)
    took = []
    started = time.monotonic()
    latest, where, log = _open_log(feature, cwd, archive_cwd)
    with log:
        if latest is not None:
            out("gate: output in %s\n" % latest)
        if where is not None:
            out("gate: attempt output in %s\n" % where)
        for key, cmd in todo:
            display = redaction.text(cmd)
            out("gate: " + key + ": " + display + "\n")
            if announce and progress is not None:
                progress("gate: %s: %s%s\n" % (key, display, "" if where is None else " (output in %s)" % where))
            log.seek(0, os.SEEK_END)  # after the last command's output, which its process wrote past our position
            log.write(("==== gate: %s: %s\n" % (key, cmd)).encode("utf-8", "surrogateescape"))
            log.flush()
            mark = log.tell()

            def tick(seconds, key=key):
                progress("gate: %s still running, %s%s\n" % (
                    key, clock(seconds), "" if where is None else ", output in %s" % where))
            began = time.monotonic()
            args, use_shell = shell(cmd)
            code, timed_out = proc.run(args, use_shell, log, timeout, cwd=cwd, env=environment,
                                       tick=tick if progress is not None else None, every=every)
            seconds = time.monotonic() - began
            took.append((key, seconds))
            log.seek(mark)
            lines = (line.decode("utf-8", "surrogateescape") for line in log)
            problem = "" if timed_out else execution.problem_lines(
                lines, success=code == 0, required=require_evidence and key in ("Test", "Quick"))
            if outcomes is not None:
                outcomes.append(Outcome(key, cmd, code, timed_out, seconds, problem))
            if timings is not None:
                timings.append((key, seconds))
            if timed_out:
                out("gate: %s timed out after %s minutes, stopped: %s\n" % (key, format(timeout, "g"), display))
                return 1
            if problem:
                out("gate: %s inconclusive: %s\n" % (key, problem))
                return 2
            if code != 0:
                log.seek(mark)
                output = log.read().decode("utf-8", "surrogateescape")
                out("gate: %s failed after %s. the last lines of its output:\n" % (key, clock(seconds)))
                out(tail(redaction.text(output)))
                return 1
    out("gate: %d command(s) passed in %s (%s)\n" % (
        len(took), clock(time.monotonic() - started), ", ".join("%s %s" % (k, clock(t)) for k, t in took)))
    return 0


def _writer(stream):
    def write(text):
        stream.buffer.write(text.encode("utf-8", "surrogateescape"))
        stream.buffer.flush()
    return write


def main(argv=None):
    if envvars.refuse_legacy():
        return 2
    argv = sys.argv[1:] if argv is None else argv
    sys.stdout.flush()
    sys.stderr.flush()
    return run(argv[0] if argv else "", _writer(sys.stdout), _writer(sys.stderr), progress=_writer(sys.stderr))
