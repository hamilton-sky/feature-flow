"""Ways to make a check pass without meeting it: skipped tests, silenced warnings, swallowed errors, and files
that decide which tests run. A pattern can't see a good reason, so most of these become a question for the reviewer."""

import json
import re
import tomllib

TEST = re.compile(
    r"(^|/)(test_[^/]*\.py|tests?\.py|[^/]*_test\.[a-z]+|[^/]*\.(test|spec)\.[a-z]+|[^/]*Tests?\.(php|cs|java|kt|swift)"
    r"|(?i:tests?|__tests__|spec|e2e)/.*)$"
)
# Files that decide which tests run or how. The last group replaces the test tool itself.
STEER = re.compile(
    r"(^|/)(conftest\.py|\.?pytest\.(ini|toml)|tox\.ini|setup\.cfg|noxfile\.py|\.coveragerc|\.?ruff\.toml|\.?mypy\.ini|\.flake8|\.pylintrc"
    r"|(jest|vitest|vite|playwright|cypress|karma|babel|eslint)[\w.-]*\.(config|conf|setup|workspace)\.[a-z]+"
    r"|\.eslintrc[^/]*|\.mocharc[^/]*|setupTests\.[a-z]+|tsconfig[^/]*\.json|\.pre-commit-config\.yaml|codecov\.yml|\.golangci\.ya?ml"
    r"|\.npmrc|\.yarnrc(\.yml)?|(pytest|_pytest|unittest|sitecustomize|usercustomize)(\.py|/.*))$"
)
TOOLS = ("pytest", "coverage", "ruff", "mypy", "pylint", "pyright", "tox", "nox")
PACKAGE = ("jest", "vitest", "eslintConfig", "nyc", "c8", "mocha", "ava")
TEXT = re.compile(r"\.(md|txt|rst|csv|json|svg|html|lock|orig)$")

SCRIPT = re.compile(r"\.([cm]?[jt]sx?|vue|svelte)$")
ONLY = re.compile(r"(^|[^\w.])((it|test|describe)\.only|fdescribe|fit)\b\s*[(.]")
EMPTY = re.compile(
    r"(^|[^\w.])assert\s+(True|1\s*==\s*1|not\s+False)\s*(#.*)?$|assertTrue\(\s*True\s*[,)]"
    r"|(^|[^\w.])assert\s+([A-Za-z_][\w.]*)\s*==\s*\5\s*(#.*)?$|assertEqual\(\s*([\w.]+)\s*,\s*\7\s*[,)]"
    r"|expect\(\s*true\s*\)\.(toBe\(\s*true\s*\)|toBeTruthy\(\))|expect\(\s*([A-Za-z_][\w.]*)\s*\)\.toBe\(\s*\9\s*\)",
    re.M,
)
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
        r"except[^:#]*:\s*(pass|\.\.\.)\s*$|\bsuppress\((Base)?Exception\)|catch\s*(\([^)]*\))?\s*\{\s*(/\*.*?\*/\s*)?\}"
        r"|\.catch\(\s*\(?\w*\)?\s*=>\s*\{\s*\}\s*\)",
        re.M,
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
    if STEER.search(path):
        return "it decides how the tests or checks run"
    if kind == "D" and is_test(path):
        return "a test file was deleted"
    name = path.rsplit("/", 1)[-1]
    used = re.search(rf"(^|[\s\"'`/]){re.escape(path)}($|[\s\"'`:;])", commands)
    if used or (name.lower() in ("makefile", "gnumakefile") and re.search(r":\s*`?make\b", commands)):
        return "the commands in commands.md use it"
    if name == "pyproject.toml" and _tools(repo.show(old, path)) != _tools(repo.show(new, path)):
        return "its test or check settings changed"
    if name == "package.json" and _package(repo.show(old, path)) != _package(repo.show(new, path)):
        return "its test or check settings changed"
    return ""


def _tools(text):
    try:
        data = tomllib.loads(text or "")
        tool = data.get("tool", {})
        plugins = data.get("project", {}).get("entry-points", {}), tool.get("poetry", {}).get("plugins", {})
        return [kind.get("pytest11") for kind in plugins] + [tool.get(name) for name in TOOLS]
    except (tomllib.TOMLDecodeError, AttributeError):
        return text


def _package(text):
    """The scripts that check something, every script those start, and the settings of the test tools."""
    try:
        data = json.loads(text or "{}")
        left = dict(data.get("scripts", {}))
        used = {name: left.pop(name) for name in list(left) if re.search(r"test|lint|check|type|verify|^ci", name)}
        while more := [
            name
            for name in left  # npm also starts `preunit` and `postunit` with `unit`
            if re.search(rf"\b{re.escape(name.split(':')[0])}\b", " ".join(used.values()))
            or re.sub("^(pre|post)", "", name) in used
        ]:
            used |= {name: left.pop(name) for name in more}
        return [used] + [data.get(key) for key in PACKAGE]
    except (ValueError, AttributeError, TypeError):
        return text


def lines(diff):
    """([what has to go], [(question for the reviewer, places)]) from the lines a change adds."""
    fix, found = [], {}
    path, number, before, header = "", 0, "", False
    for line in diff.split("\n"):
        if line.startswith("diff --git "):
            header = True
        elif header and line.startswith("+++ "):
            path = line[4:].rstrip("\t").strip('"').removeprefix("b/")
        elif start := re.match(r"@@ -\S+ \+(\d+)", line):
            number, before, header = int(start[1]) - 1, "", False
        elif line.startswith("+") and not header:
            number, line = number + 1, line[1:].replace("\r", "\n").strip()  # for Python a lone \r ends a line too
            if TEXT.search(path):
                continue
            place = f"{path}:{number}"
            if is_test(path) and ONLY.search(line) and SCRIPT.search(path):
                fix.append(f"{place} runs only this test")
            if is_test(path) and EMPTY.search(line):
                fix.append(f"{place} is a test that can't fail")
            if KNOWS.search(line) and not is_test(path) and not STEER.search(path):
                found.setdefault("acts on whether a test is running", []).append(place)
            for what, pattern in SOMETIMES.items():
                both = f"{before} {line}" if what == "swallows an error" else ""  # `except:` and `pass` on two lines
                if pattern.search(line) or (pattern.search(both) and not pattern.search(before)):
                    found.setdefault(what, []).append(place)
            if not re.match(r"#|//|$", line):  # a remark between `except:` and `pass` changes nothing
                before = re.sub(r"\s+(#|//).*$", "", line)
    return fix, [(f"The change {what}. Is there a good reason each time?", places) for what, places in found.items()]
