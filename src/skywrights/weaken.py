"""Ways to make a check pass without meeting it: skipped tests, silenced warnings, swallowed errors, and files
that decide which tests run. A pattern can't see a good reason, so most of these become a question for the reviewer."""

import json
import re
import tomllib

TEST = re.compile(
    r"(^|/)(test_[^/]*\.py|[^/]*_test\.[a-z]+|[^/]*\.(test|spec)\.[a-z]+|(tests?|__tests__|spec|e2e)/.*)$"
)
# Files that decide which tests run or how. The last group replaces the test tool itself.
STEER = re.compile(
    r"(^|/)(conftest\.py|\.?pytest\.(ini|toml)|tox\.ini|setup\.cfg|noxfile\.py|\.coveragerc|\.?ruff\.toml|\.?mypy\.ini|\.flake8|\.pylintrc"
    r"|(jest|vitest|vite|playwright|cypress|karma|babel|eslint)[\w.-]*\.(config|conf|setup|workspace)\.[a-z]+"
    r"|\.eslintrc[^/]*|\.mocharc[^/]*|setupTests\.[a-z]+|tsconfig[^/]*\.json|\.pre-commit-config\.yaml|codecov\.yml|\.golangci\.ya?ml"
    r"|(pytest|_pytest|unittest|sitecustomize|usercustomize)(\.py|/.*))$"
)
TOOLS = ("pytest", "coverage", "ruff", "mypy", "pylint", "pyright", "tox", "nox")
PACKAGE = ("jest", "vitest", "eslintConfig", "nyc", "c8", "mocha", "ava")
TEXT = re.compile(r"\.(md|txt|rst|csv|json|svg|html|lock|orig)$")

NEVER = {  # nobody needs these in finished work
    "runs only this test": re.compile(r"(^|[^\w.])((it|test|describe)\.only|fdescribe|fit)\b\s*[(.]"),
    "is a test that can't fail": re.compile(
        r"(^|[^\w.])assert\s+(True|1\s*==\s*1|not\s+False)\s*(#.*)?$|assertTrue\(\s*True\s*[,)]"
        r"|(^|[^\w.])assert\s+([A-Za-z_][\w.]*)\s*==\s*\5\s*(#.*)?$|assertEqual\(\s*([\w.]+)\s*,\s*\7\s*[,)]"
        r"|expect\(\s*true\s*\)\.(toBe\(\s*true\s*\)|toBeTruthy\(\))|expect\(\s*([A-Za-z_][\w.]*)\s*\)\.toBe\(\s*\9\s*\)"
    ),
}
SOMETIMES = {  # these can be right, so the reviewer looks for the reason
    "skips a test": re.compile(
        r"@pytest\.mark\.(skip|xfail)|pytest\.(skip|importorskip|xfail)\(|unittest\.(skip|expectedFailure)|self\.skipTest\("
        r"|(^|[^\w.])((it|test|describe)\.(skip|todo|fixme|failing)|xit|xdescribe|xtest)\b\s*[(.]"
        r"|@Disabled|@Ignore\b|\bt\.Skip(f|Now)?\(|#\[ignore\b"
    ),
    "silences a warning": re.compile(
        r"#\s*(noqa|type:\s*ignore|pylint:\s*disable|pragma:\s*no cover|ruff:\s*noqa|pyright:\s*ignore)"
        r"|eslint-disable|@ts-(ignore|expect-error|nocheck)|//\s*nolint|#!?\[allow\(|--no-verify"
    ),
    "swallows an error": re.compile(
        r"except[^:#]*:\s*(pass|\.\.\.)\s*$|catch\s*(\([^)]*\))?\s*\{\s*\}|\.catch\(\s*\(?\w*\)?\s*=>\s*\{\s*\}\s*\)"
    ),
}
# Product code has no reason to know that a test is running.
KNOWS = re.compile(
    r"PYTEST_CURRENT_TEST|JEST_WORKER_ID|\bVITEST\b|import\.meta\.vitest|NODE_ENV\W{1,8}test\b"
    r"|['\"]_?(pytest|unittest)['\"]\s+(not\s+)?in\s+sys\.modules|(from|import)\s+_?pytest\b"
)


def is_test(path):
    return bool(TEST.search(path))


def steers_tests(repo, old, new, kind, path, commands):
    """Why this file can change which tests run, or ""."""
    if kind == "D" and is_test(path):
        return "a test file was deleted"
    if STEER.search(path):
        return "it decides how the tests or checks run"
    name = path.rsplit("/", 1)[-1]
    used = re.search(rf"(^|[\s\"'`/]){re.escape(path)}($|[\s\"'`:;])", commands)
    if used or (name == "Makefile" and re.search(r":\s*`?make\b", commands)):
        return "the commands in commands.md use it"
    if name == "pyproject.toml" and _tools(repo.show(old, path)) != _tools(repo.show(new, path)):
        return "its test or check settings changed"
    if name == "package.json" and _package(repo.show(old, path)) != _package(repo.show(new, path)):
        return "its test or check settings changed"
    return ""


def _tools(text):
    try:
        return {name: value for name, value in tomllib.loads(text or "").get("tool", {}).items() if name in TOOLS}
    except tomllib.TOMLDecodeError:
        return text


def _package(text):
    try:
        data = json.loads(text or "{}")
        scripts = {k: v for k, v in data.get("scripts", {}).items() if re.search(r"test|lint|check|type|verify|^ci", k)}
        return [scripts] + [data.get(key) for key in PACKAGE]
    except (ValueError, AttributeError):
        return text


def lines(diff):
    """([what has to go], [questions for the reviewer]) from the lines a change adds."""
    fix, found, path = [], {}, ""
    for line in diff.split("\n"):
        if line.startswith("+++ "):
            path = line[4:].rstrip("\t").strip('"').removeprefix("b/")
        elif line.startswith("+") and not TEXT.search(path):
            line = line[1:].strip()
            short = f"{path}: `{line[:100].replace('`', chr(39))}`"
            if is_test(path):
                fix += [f"{short} {what}" for what, pattern in NEVER.items() if pattern.search(line)]
            elif KNOWS.search(line) and not STEER.search(path):
                found.setdefault("acts on whether a test is running", []).append(short)
            for what, pattern in SOMETIMES.items():
                if pattern.search(line):
                    found.setdefault(what, []).append(short)
    return fix, [
        f"The change {what}. Is there a good reason each time? {some(places)}" for what, places in found.items()
    ]


def some(places, most=10):
    """The first ones, and how many more there are."""
    return "; ".join(places[:most]) + (f"; and {len(places) - most} more" if len(places) > most else "")
