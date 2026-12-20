"""One read of a commands.md file, shared by the planner, previews and execution."""

from dataclasses import dataclass
from pathlib import Path
import hashlib
import re


# Check and Story lines can repeat. These commands have exactly one slot each.
SINGLE = frozenset(("Build", "Test", "Lint", "Typecheck", "Security", "Quick", "Smoke", "Setup", "Run", "Preflight", "Acceptance"))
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
        if key == "Model policy" and value.strip().lower() not in ("economy", "balanced", "quality"):
            doc.errors.append("commands.md line %d: invalid Model policy" % number)
        if key == "Test evidence" and value.strip() != "required":
            doc.errors.append("commands.md line %d: Test evidence must be required" % number)
        policy = key in ("Model policy", "Sensitive", "Shared", "Rules", "Requirements", "Test evidence",
                         "Acceptance criteria", "Acceptance existing", "Acceptance missing")
        if policy and any("'" in token or '"' in token for _, _, token in _PATH.findall(value.replace("`", ""))):
            doc.errors.append("commands.md line %d: unmatched quote in %s" % (number, key))
        if (key in SINGLE or policy) and key in doc.fields:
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


def project(root="."):
    return Path(root) / ".feature-flow" / "commands.md"


def resolve(plan_folder, root="."):
    """Choose one document. Relative paths stay relative to the caller's checkout."""
    local = Path(plan_folder) / "commands.md"
    here = Path(root) / local
    shared = project(root)
    if here.exists() or here.is_symlink() or not (shared.exists() or shared.is_symlink()):
        return local
    return shared.absolute() if local.is_absolute() else project()


def digest(path):
    """Pin a portable checkout, allowing Git's LF to CRLF conversion."""
    return hashlib.sha256(Path(path).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def nested_project(top, folder, cwd="."):
    """Root-level commands must execute from the root. Legacy subproject plans stay local."""
    if top is None or Path(top).resolve() == Path(cwd).resolve():
        return False
    local = Path(cwd) / folder / "commands.md"
    return not local.is_file() and (project(top).exists() or project(top).is_symlink())


def mode(folder, root="."):
    """Project commands are shared. Only the spec can select a mode for this plan."""
    path = Path(root) / resolve(folder, root)
    spec = Path(root) / folder / "spec.md"
    if path == spec.parent / "commands.md":
        return optional(path).value("Mode")
    return shared_mode(optional(spec).text, optional(path).text)


def shared_mode(spec, settings):
    """Resolve the same mode for committed Block Flow blobs and the working tree."""
    return parse(spec).value("Mode") or parse(settings).value("Mode") or "feature"
