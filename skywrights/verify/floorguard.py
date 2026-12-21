"""The floor guard.

usage: python3 scripts/floor-guard.py <feature> <NN> [base-commit] [plan-commit]
looks at the diff from base-commit (default HEAD~1) to HEAD for ways of weakening the bar
instead of meeting it: skipped tests, silenced checks, empty catches, deleted tests,
lowered thresholds, edited lint or test config.
it also protects the plan from the worker: only the ticket's own Status line and Answer,
appended lines in map.md and learnings.md may change, and nothing else under the plans folder.
a ticket can allow categories with a line "Floor: allow skip, suppress" (skip, suppress,
empty-catch, test-delete, threshold, trivial-assert, config, ticket-edit, commands-edit). the line is
read from the ticket as it was at base-commit, so a worker cannot excuse itself. commands.md may allow a category
for the whole plan, with a reason: "Floor: allow config, reason: we are upgrading eslint" (only the diff's
categories: skip, suppress, empty-catch, test-delete, threshold, trivial-assert, config); it is read at
base-commit too, and a line without a reason is itself a finding.
commands.md's `Floorguard:` line may name a JSON file of the project's own patterns (plan.floor_patterns), read at
the plan commit too and added to the built-in SKIP, SUPPRESS, THRESHOLD, DELETED_TEST and CONFIG patterns; a change
to that file is a config finding.
run it from the repo root. exit 0 clean, 1 findings, 2 usage error.

Text is str (UTF-8 with errors="surrogateescape", so any byte comes back out unchanged).
"""

import json
import os
import re
import subprocess
import sys

from skywrights.infra import envvars, git
from skywrights.plan import commands, floor_patterns, tickets

USAGE = "usage: python3 scripts/floor-guard.py <feature> <NN> [base-commit] [plan-commit]"

SKIP = re.compile(r"@pytest\.mark\.(skip|xfail)|pytest\.skip\(|(^|[^A-Za-z_])(it|test|describe)\.(skip|todo)\("
                  r"|(^|[^A-Za-z_])(xit|xdescribe|xtest)\(|@Disabled|t\.Skip\(|#\[ignore\]|unittest\.skip"
                  r"|self\.skipTest\(|pytest\.importorskip|@unittest\.expectedFailure|t\.Skipf\(|t\.SkipNow\(|#\[ignore = ")
FOCUSED = re.compile(r"\.only\(|(?<!def )(?<![A-Za-z0-9_.])(fit|fdescribe)\(")
SUPPRESS = re.compile(r"# noqa|# type: ignore|# pylint: disable|# pragma: no cover|# fmt: off|# ruff: noqa"
                      r"|eslint-disable|@ts-ignore|@ts-expect-error|// nolint|#\[allow\(|--no-verify")
EMPTY_CATCH = re.compile(r"except[^:]*:[ \t]*pass[ \t]*$|catch[ \t]*(\([^)]*\))?[ \t]*\{[ \t]*\}")
# an assertion that cannot fail, added to a test file: assert True, assertEqual(x, x), expect(true), expect(x).toBe(x)
TRIVIAL = (re.compile(r"(^|[^A-Za-z_.])assert\s+(True|1\s*==\s*1|not\s+False)\s*(#.*)?$"),
           re.compile(r"assertTrue\(\s*True\s*[,)]"),
           re.compile(r"assertEqual\(\s*([A-Za-z_][\w.]*|\d+)\s*,\s*\1\s*[,)]"),
           re.compile(r"(^|[^A-Za-z_.])assert\s+([A-Za-z_][\w.]*)\s*==\s*\2\s*(#.*)?$"),
           re.compile(r"expect\(\s*true\s*\)\.(toBe\(\s*true\s*\)|toBeTruthy\(\))"),
           re.compile(r"expect\(\s*([A-Za-z_][\w.]*)\s*\)\.toBe\(\s*\1\s*\)"))
THRESHOLD = re.compile(r"fail_under|fail-under|coverageThreshold|cov-fail-under")
DELETED_TEST = re.compile(r"(^|/)(test_[^/]*\.py|[^/]*_test\.[a-z]+|[^/]*\.(test|spec)\.[a-z]+|tests?/|__tests__/)")
# Makefile is judged by content, not name: a Makefile change only counts when the plan's commands.md has a
# Build, Test, Lint or Smoke command that starts with make, so a build that does not run make may edit it.
CONFIG = re.compile(r"(^|/)(\.eslintrc[^/]*|eslint\.config\.[a-z]+|ruff\.toml|\.ruff\.toml|mypy\.ini|pytest\.ini"
                    r"|tox\.ini|tsconfig[^/]*\.json|jest\.config\.[a-z]+|vitest\.config\.[a-z]+"
                    r"|\.pre-commit-config\.yaml|\.github/workflows/[^/]*|\.azure/.*"
                    r"|\.coveragerc|\.flake8|\.pylintrc|\.golangci\.ya?ml|karma\.conf\.[^/]*"
                    r"|playwright\.config\.[^/]*|cypress\.config\.[^/]*|codecov\.yml|\.nycrc[^/]*)$")
PYPROJECT_SECTIONS = re.compile(r"tool\.(pytest|coverage|ruff|pylint)(\..*)?$|tool\.(mypy|pyright|black|isort)(\..*)?$")
SETUP_SECTIONS = re.compile(r"tool:pytest|flake8|mypy|coverage:")
SECTION_HEADER = re.compile(r"^\s*\[\[?\s*([A-Za-z0-9_.:\-\"' ]+?)\s*\]\]?\s*(#.*)?$")
HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
PACKAGE_KEYS = ("jest", "scripts", "eslintConfig", "nyc", "c8", "mocha", "ava")
CONFTEST_WORDS = ("collect_ignore", "pytest_collection_modifyitems", "deselect", "skip")
MAKE_COMMAND = re.compile(r"^\s*(Build|Test|Lint|Smoke):\s*`?make\b", re.M)
ASSERT_LINE = re.compile(r"assert|expect\(")
SPACE_CHARS = " \t\n\v\f\r"


class Patterns:
    """The pattern sets the guard searches with: the built-in ones, plus a project's (floor_patterns.parse)."""

    def __init__(self, extra=None, own_file=""):
        extra = extra or {}
        self.skip = [SKIP] + extra.get("SKIP", [])
        self.suppress = [SUPPRESS] + extra.get("SUPPRESS", [])
        self.threshold = [THRESHOLD] + extra.get("THRESHOLD", [])
        self.tests = [DELETED_TEST] + extra.get("DELETED_TEST", [])
        own = [re.compile("^%s$" % re.escape(own_file))] if own_file else []
        self.config = [CONFIG] + extra.get("CONFIG", []) + own

    def is_test(self, path):
        return _hit(self.tests, path)


BUILT_IN = Patterns()


def _hit(patterns, text):
    return any(p.search(text) for p in patterns)


def _records(text):
    """Lines split on newline only; a last line without one still counts."""
    if not text:
        return []
    lines = text.split("\n")
    if lines[-1] == "":
        lines.pop()
    return lines


def _strip_newlines(text):
    """What $(...) does to a command's output."""
    return text.rstrip("\n")


def allow_line(source):
    """The categories named on the first `Floor:` line in the first 20 lines, lower case."""
    for n, line in enumerate(_records(source), 1):
        if n > 20:
            break
        if line.startswith("Floor:"):
            v = re.sub(r"^floor:[ \t]*allow[ \t]*", "", line.lower(), count=1)
            return v.replace(",", " ")
    return ""


PLAN_ALLOWS = ("skip", "suppress", "empty-catch", "test-delete", "threshold", "trivial-assert", "config")


def plan_allow(text):
    """(the categories a commands.md `Floor:` line allows for the whole plan, the reason, a problem or "")."""
    for line in (text or "").split("\n"):
        if line.startswith("Floor:"):
            value = line[len("Floor:"):].replace("`", "").strip()
            if not value or value.startswith("<"):
                return "", "", ""
            m = re.search(r"(?i),?\s*reason:", value)
            what, why = (value[:m.start()], value[m.end():]) if m else (value, "")
            cats = re.sub(r"^allow[ \t]*", "", what.strip().lower()).replace(",", " ").split()
            bad = [c for c in cats if c not in PLAN_ALLOWS]
            if bad:
                return "", "", "commands.md's Floor: line may allow only %s for the whole plan, not %s" % (
                    ", ".join(PLAN_ALLOWS), ", ".join(bad))
            if not why.strip():
                return "", "", ("commands.md's Floor: line needs a reason: Floor: allow %s, reason: <why the bar moves>"
                                % ", ".join(cats))
            return " ".join(cats), why.strip(), ""
    return "", "", ""


def diff_findings(diff, allow, patterns=BUILT_IN):
    """The pass over added lines: skip, suppress, empty-catch, threshold and trivial-assert."""
    allow = " " + allow + " "
    out = []
    file = ""

    def report(cat, text):
        if (" " + cat + " ") in allow:
            return
        text = re.sub(r"^[ \t]+", "", text, count=1)
        out.append(cat + ": " + file + ": " + text[:100] + "\n")

    for record in _records(diff):
        if record.startswith("+++ "):
            file = record[4:].rstrip("\t").removeprefix("b/")
            continue
        if record.startswith("+"):
            line = record[1:]
            if _hit(patterns.skip, line) or (FOCUSED.search(line) and patterns.is_test(file)):
                report("skip", line)
            if _hit(patterns.suppress, line):
                report("suppress", line)
            if EMPTY_CATCH.search(line):
                report("empty-catch", line)
            if _hit(patterns.threshold, line):
                report("threshold", line)
            if patterns.is_test(file) and any(r.search(line) for r in TRIVIAL):
                report("trivial-assert", line)
    return "".join(out)


def frozen(text):
    """The ticket without its first Status line and from its Answer or Review findings on."""
    out = []
    seen = False
    for n, line in enumerate(_records(text), 1):
        if n <= 20 and not seen and line.startswith("Status:"):
            seen = True
            continue
        if re.match(r"## (Answer|Review findings)", line):
            break
        out.append(line + "\n")
    # A hand-written ticket can acquire its first Answer section during a
    # build. Ignore only the blank separator, preserving the body verbatim.
    while out and not out[-1].strip(" \t\n"):
        out.pop()
    return "".join(out)


def count_removed_real_lines(diff):
    n = 0
    for line in _records(diff):
        if line.startswith("---"):
            continue
        if line.startswith("-"):
            text = line[1:].strip(" \t")
            if text != "" and not re.match(r"(- )?<", text):
                n += 1
    return n


def count_assertions(diff, patterns=BUILT_IN):
    """(removed, added) assertion lines, counting only files whose path looks like a test."""
    removed = added = 0
    old = new = False
    for line in _records(diff):
        if line.startswith("--- "):
            old = patterns.is_test(line[4:].strip(" \t").removeprefix("a/"))
        elif line.startswith("+++ "):
            new = patterns.is_test(line[4:].strip(" \t").removeprefix("b/"))
        elif line.startswith("-") and old and ASSERT_LINE.search(line):
            removed += 1
        elif line.startswith("+") and new and ASSERT_LINE.search(line):
            added += 1
    return removed, added


def _find_ticket(dir_, num, cwd=None):
    """The first match of the glob "$DIR"/"$NUM"-*.md, or None. The folder is read under cwd when given;
    the path returned is as the glob would print it."""
    prefix = dir_ + "/" + num + "-"
    folder, start = os.path.split(prefix)
    try:
        names = os.listdir(_under(cwd, folder or "."))
    except OSError:
        return None
    hits = sorted(name for name in names
                  if name.startswith(start) and name.endswith(".md") and len(name) >= len(start) + 3
                  and (start.startswith(".") or not name.startswith(".")))
    return prefix + hits[0][len(start):] if hits else None


def _under(cwd, path):
    """path read from cwd: the path itself when cwd is None or the path is absolute."""
    return path if cwd is None else os.path.join(cwd, path)


class _Guard:
    def __init__(self, err, cwd=None):
        self.err = err
        self.cwd = cwd

    def git(self, *args, quiet=False):
        result = subprocess.run(["git"] + list(args), stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=self.cwd)
        stdout = result.stdout.decode("utf-8", "surrogateescape")
        stderr = result.stderr.decode("utf-8", "surrogateescape")
        if stderr and not quiet:
            self.err(stderr)
        return result.returncode, stdout


def _work_findings(g, base, c_path, patterns, allow, paths):
    outside = ["--", *paths]
    rc, diff = g.git("-c", "core.quotePath=false", "diff", "--no-relative", "--no-color", "--unified=0", base, "HEAD", *outside)
    if rc != 0:
        return rc, "", ""
    findings = _strip_newlines(diff_findings(diff, allow, patterns))

    rc, data = g.git("diff", "--no-relative", "--name-status", "-z", "--no-renames", base, "HEAD", *outside)
    if rc:
        return rc, "", ""
    changes = _name_status(data)
    deleted = [path for status, path in changes if status == "D" and patterns.is_test(path)]
    if deleted and "test-delete" not in allow.split():
        findings += "\n" + "\n".join("test-delete: " + p for p in deleted)

    touched = [path for _, path in changes if _hit(patterns.config, path)]
    touched += _content_config(g, base, _under(g.cwd, c_path), changes)
    if touched and "config" not in allow.split():
        findings += "\n" + "\n".join("config: " + p for p in touched)

    return 0, findings, diff


def direct_findings(base, document, cwd):
    """Apply the same guard to the whole direct change, without ticket exceptions."""
    g = _Guard(lambda _: None, cwd)
    patterns, problem = _project_patterns(g, base, document.text, cwd)
    if problem:
        raise ValueError(problem)
    rc, findings, diff = _work_findings(g, base, commands.project().as_posix(), patterns, "", [])
    if rc:
        raise ValueError("could not inspect the direct change")
    removed, added = count_assertions(diff, patterns)
    if removed > added:
        findings += "\nremoved test assertions need review"
    return findings.strip()


def run(argv, out, err, environ=None, cwd=None, *, approved_flow=""):
    """Run the guard. out and err take text; returns the exit code. cwd is the repo folder its git runs in and
    the plan folder is read under, None for the working folder; the paths it prints stay relative."""
    environ = os.environ if environ is None else environ
    feature = argv[0] if len(argv) > 0 else ""
    num = argv[1] if len(argv) > 1 else ""
    base = argv[2] if len(argv) > 2 and argv[2] else "HEAD~1"
    plan = argv[3] if len(argv) > 3 and argv[3] else base  # where the plan is read: a kept start's repaired plan
    if not feature or not num:
        err(USAGE + "\n")
        return 2

    root = envvars.get("dir", environ=environ) or "plans"
    dir_ = tickets.ticket_folder(os.path.join(root, feature), environ).as_posix()
    ticket = _find_ticket(dir_, num, cwd)
    if ticket is None or not os.path.exists(_under(cwd, ticket)):
        err("no ticket %s in %s\n" % (num, dir_))
        return 2

    g = _Guard(err, cwd)
    if g.git("cat-file", "-e", "%s:./%s" % (plan, ticket), quiet=True)[0] == 0:
        source = _strip_newlines(g.git("show", "%s:./%s" % (plan, ticket), quiet=True)[1])
    else:
        try:
            with open(_under(cwd, ticket), encoding="utf-8", errors="surrogateescape") as f:
                source = _strip_newlines(f.read())
        except OSError as e:
            err("cat: %s: %s\n" % (ticket, e.strerror))
            return 1
    allow = allow_line(source)
    c_path, plan_text = _approved_commands(g, plan, "./%s/%s/commands.md" % (root, feature))
    plan_text = _strip_newlines(plan_text)
    plan_cats, _, plan_problem = plan_allow(plan_text)
    if plan_problem:
        out("floor guard: %s\n" % plan_problem)
        return 1
    patterns, problem = _project_patterns(g, plan, plan_text, cwd)
    if problem:
        out("floor guard: %s\n" % problem)
        return 1
    allow = (allow + " " + plan_cats).strip()
    allow_words = " %s " % allow

    def allows(cat):
        return (" %s " % cat) in allow_words

    rc, findings, diff = _work_findings(g, base, c_path, patterns, allow, git.diff_scope(root))
    if rc:
        return rc

    def rel(path):
        p = g.git("ls-files", "--full-name", "-z", "--", path, quiet=True)[1].split("\0")
        if p and p[0]:
            return p[0]
        return path[2:] if path.startswith("./") else path

    def show(rev, path):
        return g.git("show", "%s:%s" % (rev, path), quiet=True)[1]

    t_rel = rel(ticket)
    m_rel = rel("%s/%s/map.md" % (root, feature))
    c_rel = rel(c_path)
    l_rel = rel("%s/%s/learnings.md" % (root, feature))
    d_rel = rel("%s/%s/decisions.md" % (root, feature))  # the conductor appends consultants' answers mid-build
    a_rel = m_rel.rsplit("/", 1)[0] + "/acceptance/"

    added = []

    def add_finding(cat, path, text):
        added.append("%s: %s: %s" % (cat, path, text))

    rc, data = g.git("diff", "--no-relative", "--name-status", "-z", "--no-renames", plan, "HEAD", "--", root, c_path)
    if rc:
        return rc
    for st, path in _name_status(data):
        if approved_flow and path == approved_flow:
            continue
        if path == t_rel:
            if allows("ticket-edit"):
                continue
            if st != "M":
                add_finding("ticket-edit", path, "the ticket was added or deleted")
            elif frozen(show(plan, path)) != frozen(show("HEAD", path)):
                add_finding("ticket-edit", path, "text outside the Status line and the Answer was changed")
        elif path in (m_rel, l_rel, d_rel):
            if allows("ticket-edit"):
                continue
            if st == "D":
                add_finding("ticket-edit", path, "the file was deleted")
            elif st == "M" and count_removed_real_lines(_file_diff(g, plan, path)) > 0:
                add_finding("ticket-edit", path, "existing lines were removed or rewritten (append only)")
        elif path == c_rel:
            if not allows("commands-edit"):
                add_finding("commands-edit", path, "the frozen commands file was changed")
        elif path.startswith(a_rel):  # no Floor line allows it: only the tester writes there
            add_finding("acceptance-edit", path, "the tester's acceptance tests were changed. if one is wrong, ask the "
                        "product owner with ## Ask: po")
        else:
            if not allows("ticket-edit"):
                add_finding("ticket-edit", path, "only your own ticket, map.md and learnings.md may change")
    for line in added:
        findings += "\n" + line

    findings = "\n".join(line for line in findings.split("\n") if line.strip(SPACE_CHARS))

    removed_asserts, added_asserts = count_assertions(diff, patterns)
    if removed_asserts > added_asserts:
        out("warning: %d assertion line(s) removed, %d added. check that no test got weaker.\n"
            % (removed_asserts, added_asserts))

    if findings:
        out("floor guard: the diff weakens the bar instead of meeting it\n")
        out(findings + "\n")
        out("if a finding is intended, the ticket needs a line like: Floor: allow <category>\n")
        return 1
    out("floor guard: clean\n")
    return 0


def _file_diff(g, base, path):
    """The zero-context diff of one file."""
    return g.git("diff", "--no-relative", "--no-color", "--unified=0", base, "HEAD", "--", ":(top,literal)" + path)[1]


def _approved_commands(guard, plan, legacy):
    """Resolve the source in the approved revision even when a builder has moved or deleted it."""
    for path in (legacy, "./" + commands.project().as_posix()):
        code, text = guard.git("show", "%s:%s" % (plan, path), quiet=True)
        if not code:
            return path.removeprefix("./"), text
    return legacy.removeprefix("./"), ""


def test_patterns(plan, commands, cwd=None):
    """Use the same approved pattern file as the floor guard during historical test discovery."""
    guard = _Guard(lambda _: None, cwd)
    _, text = _approved_commands(guard, plan, commands)
    patterns, problem = _project_patterns(guard, plan, text, cwd)
    if problem:
        raise ValueError(problem)
    return patterns


def _project_patterns(g, plan, plan_text, cwd):
    """(Patterns, a problem or "") from the file commands.md's `Floorguard:` line names, read at the plan commit
    (else the working copy, as the ticket is). Without the line: the built-in patterns."""
    name = tickets.commands_text_value(plan_text, "Floorguard").strip()
    if not name:
        return BUILT_IN, ""
    name = name[2:] if name.startswith("./") else name
    if g.git("cat-file", "-e", "%s:./%s" % (plan, name), quiet=True)[0] == 0:
        text = g.git("show", "%s:./%s" % (plan, name), quiet=True)[1]
    else:
        try:
            with open(_under(cwd, name), encoding="utf-8", errors="surrogateescape") as f:
                text = f.read()
        except OSError:
            return BUILT_IN, "commands.md's Floorguard: line names %s, which does not exist" % name
    try:
        return Patterns(floor_patterns.parse(text, name), own_file=name), ""
    except floor_patterns.BadPatterns as err:
        return BUILT_IN, "commands.md's Floorguard: line: %s" % err


def _section_of(lines, number, name_pattern):
    """The last [section] header at or above a 1-based line number, and whether it is a guarded one."""
    for line in reversed(lines[:number]):
        m = SECTION_HEADER.match(line)
        if m:
            return bool(name_pattern.match(m.group(1)))
    return False


def _guarded_toml(g, base, path, pattern):
    """Does any changed line of a pyproject.toml or setup.cfg sit in a guarded section?"""
    old = g.git("show", "%s:%s" % (base, path), quiet=True)[1].split("\n")
    new = g.git("show", "HEAD:%s" % path, quiet=True)[1].split("\n")
    diff = _file_diff(g, base, path)
    for line in diff.split("\n"):
        m = HUNK.match(line)
        if not m:
            continue
        old_start, old_len = int(m.group(1)), int(m.group(2) or 1)
        new_start, new_len = int(m.group(3)), int(m.group(4) or 1)
        for n in range(old_start, old_start + old_len):
            if _section_of(old, n, pattern):
                return True
        for n in range(new_start, new_start + new_len):
            if _section_of(new, n, pattern):
                return True
    return False


def _package_json_changed(g, base, path):
    def load(rev):
        data = g.git("show", "%s:%s" % (rev, path), quiet=True)[1]
        try:
            return data, json.loads(data)
        except ValueError:
            return data, None
    old, old_json = load(base)
    new, new_json = load("HEAD")
    if old_json is None or new_json is None:
        return old != new
    if not isinstance(old_json, dict) or not isinstance(new_json, dict):
        return old_json != new_json
    return any(old_json.get(k) != new_json.get(k) for k in PACKAGE_KEYS)


def _content_config(g, base, commands, changes):
    """config findings for files judged by what changed in them, not by their name."""
    found = []
    for _, path in changes:
        name = path.rsplit("/", 1)[-1]
        if name == "pyproject.toml" and _guarded_toml(g, base, path, PYPROJECT_SECTIONS):
            found.append("config: " + path)
        elif name == "setup.cfg" and _guarded_toml(g, base, path, SETUP_SECTIONS):
            found.append("config: " + path)
        elif name == "package.json" and _package_json_changed(g, base, path):
            found.append("config: " + path)
        elif name == "conftest.py":
            diff = _file_diff(g, base, path)
            added = [l for l in diff.split("\n") if l.startswith("+") and not l.startswith("+++")]
            if any(w in l for l in added for w in CONFTEST_WORDS):
                found.append("config: " + path)
        elif name == "Makefile":
            try:
                with open(commands, encoding="utf-8", errors="surrogateescape") as f:
                    if MAKE_COMMAND.search(f.read()):
                        found.append("config: " + path)
            except OSError:
                pass
    return found


def _name_status(data):
    """Pairs from git diff --name-status -z --no-renames, including whitespace in names."""
    fields = iter(data.split("\0"))
    return list(zip(fields, fields))


def main(argv=None):
    """The command line: writes to stdout and stderr as UTF-8."""
    if envvars.refuse_legacy():
        return 2
    argv = sys.argv[1:] if argv is None else argv

    def writer(stream):
        def write(text):
            stream.buffer.write(text.encode("utf-8", "surrogateescape"))
            stream.buffer.flush()
        return write

    sys.stdout.flush()
    return run(argv, writer(sys.stdout), writer(sys.stderr))
