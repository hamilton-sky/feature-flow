"""One read of a commands.md file, shared by the planner, previews and execution."""

from dataclasses import dataclass
from pathlib import Path
import re


# Check and Story lines can repeat. These commands have exactly one slot each.
SINGLE = frozenset(("Build", "Test", "Lint", "Typecheck", "Security", "Quick", "Smoke", "Setup", "Run", "Acceptance"))
_PATH = re.compile(r'''"([^"]*)"|'([^']*)'|([^,\s]+)''')


def paths(value):
    """Keep legacy comma/space lists, with quotes for paths containing spaces or commas."""
    return [path for match in _PATH.finditer(value.replace("`", "")) for path in match.groups() if path]


def _unwrap(value):
    """Remove the Markdown delimiters while preserving backticks in a shell command."""
    value = value.lstrip(" \t").rstrip("\r")
    if value.startswith("`") and value.rstrip().endswith("`"):
        return value.rstrip()[1:-1]
    return value


@dataclass
class Document:
    text: str
    fields: dict
    checks: list
    errors: list

    def raw(self, key):
        return self.fields.get(key, "")

    def value(self, key):
        value = self.raw(key)
        return "" if value.startswith("<") else value


def parse(text):
    doc = Document(text, {}, [], [])
    for number, line in enumerate(text.split("\n"), 1):
        key, colon, body = line.partition(":")
        if not colon or not key or key[0].isspace():
            continue
        value = _unwrap(body)
        if key in SINGLE and key in doc.fields:
            doc.errors.append("commands.md line %d: duplicate %s command" % (number, key))
        doc.fields.setdefault(key, value)
        if key.startswith(("Check ", "Check\t")):
            pattern = _unwrap(key[5:].strip())
            if pattern.startswith(("'", '"')):
                if len(pattern) < 2 or pattern[-1] != pattern[0]:
                    doc.errors.append("commands.md line %d: unmatched quote in Check path" % number)
                    continue
                pattern = pattern[1:-1]
            if not pattern.strip():
                doc.errors.append("commands.md line %d: Check needs a path" % number)
            elif value.strip() and not value.strip().startswith("<"):
                doc.checks.append((pattern, value.strip()))
    return doc


def read(path):
    return parse(Path(path).read_text(encoding="utf-8", errors="surrogateescape"))


def optional(path):
    """Read a plan that may not have been created yet, or reuse a caller's snapshot."""
    if isinstance(path, Document):
        return path
    return read(path) if Path(path).is_file() else parse("")
