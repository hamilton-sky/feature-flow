"""Role-scoped specialty definitions and selection from approved plan metadata."""

import json
import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path

from feature_flow.plan import builders

LABELS = {
    "builder": "Builder",
    "reviewer": "Reviewer",
    "tester": "Tester",
    "architect": "Architect",
    "designer": "Designer",
    "po": "PO",
}
ROLES = tuple(LABELS)
REGISTRY_FILE = "specialties.json"
MAX_REGISTRY_BYTES = 32_768
_SLUG = re.compile(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*")
_FOCUS = re.compile(r"[A-Za-z0-9][A-Za-z0-9 (),/&+.-]{0,99}")

BUILTIN_SPECIALTIES = {
    "builder": {
        "frontend": ("UI conventions", "Responsive behavior", "Client state and error handling"),
        "backend": ("Service contracts", "Persistence and failure handling", "Operational behavior"),
        "docs": ("Reader tasks", "Terminology", "Examples that match the current behavior"),
        "security": ("Trust boundaries", "Authorization", "Safe defaults and auditability"),
        "accessibility": ("Semantic structure", "Keyboard navigation", "Accessible names and state"),
        "api-compatibility": ("Stable contracts", "Existing clients", "Migration paths"),
    },
    "reviewer": {
        "frontend": ("State transitions", "Rendering and responsive regressions", "Interaction consistency"),
        "backend": ("Data integrity", "Concurrency and failure modes", "Service contracts"),
        "security": ("Trust boundaries", "Missing authorization checks", "Sensitive data handling"),
        "accessibility": ("Keyboard and focus regressions", "Accessible names", "Nonvisual feedback"),
        "api-compatibility": ("Breaking contract changes", "Existing consumers", "Migration and rollback"),
    },
    "tester": {
        "frontend": ("User interactions", "Loading and error states", "Responsive behavior"),
        "backend": ("Observable service behavior", "Boundary cases", "Failure and recovery"),
        "security": ("Authorization outcomes", "Invalid input handling", "Sensitive data exposure"),
        "accessibility": ("Keyboard-only journeys", "Focus order", "Semantics and announcements"),
        "api-compatibility": ("Existing client contracts", "Version interoperability", "Error responses"),
    },
    "architect": {
        "frontend": ("UI boundaries", "State ownership", "Rendering strategy"),
        "backend": ("Service boundaries", "Data ownership", "Reliability and evolution"),
        "security": ("Trust boundaries", "Least privilege", "Sensitive data flows"),
        "accessibility": ("Shared accessibility patterns", "Platform semantics", "Component contracts"),
        "api-compatibility": ("Contract evolution", "Versioning and deprecation", "Consumer migration"),
    },
    "designer": {
        "frontend": ("Interaction states", "Responsive layouts", "Design system consistency"),
        "security": ("User-visible permission boundaries", "Consent clarity", "Sensitive information exposure"),
        "accessibility": ("Inclusive navigation", "Contrast and reading order", "Alternative interactions"),
    },
    "po": {
        "frontend": ("User journeys", "Interaction acceptance criteria", "Release scope"),
        "backend": ("Observable service outcomes", "Operational users", "Delivery dependencies"),
        "security": ("Security acceptance criteria", "Data stewardship", "Risk ownership"),
        "accessibility": ("Inclusive outcomes", "Accessibility acceptance criteria", "Affected users"),
        "api-compatibility": ("Consumer impact", "Migration acceptance criteria", "Release communication"),
    },
}


@dataclass(frozen=True)
class Selection:
    role: str
    profile: str
    focus: tuple
    reason: str
    source: str


def _unique_keys(pairs):
    value = dict(pairs)
    if len(value) != len(pairs):
        raise ValueError("duplicate JSON property")
    return value


def parse_registry(text):
    """Read a bounded registry of role, profile slug and plain-text focus topics."""
    registry = {role: dict(profiles) for role, profiles in BUILTIN_SPECIALTIES.items()}
    try:
        if len(text.encode("utf-8")) > MAX_REGISTRY_BYTES:
            raise ValueError("file exceeds %d bytes" % MAX_REGISTRY_BYTES)
        data = json.loads(text, object_pairs_hook=_unique_keys)
        if (not isinstance(data, dict) or set(data) != {"profiles"}
                or not isinstance(data["profiles"], list) or len(data["profiles"]) > 64):
            raise ValueError("expected a profiles list with at most 64 entries")
        for index, entry in enumerate(data["profiles"], 1):
            if not isinstance(entry, dict) or set(entry) != {"role", "profile", "focus"}:
                raise ValueError("entry %d must have only role, profile and focus fields" % index)
            role, profile, focus = entry["role"], entry["profile"], entry["focus"]
            if not isinstance(role, str) or role not in registry:
                raise ValueError("entry %d has an unknown role" % index)
            if (not isinstance(profile, str) or len(profile) > 48 or not _SLUG.fullmatch(profile)
                    or profile in ("none", "inherit")):
                raise ValueError("entry %d must use a lowercase, hyphenated profile slug" % index)
            if profile in registry[role]:
                raise ValueError("entry %d duplicates a built-in or registered %s profile" % (index, role))
            if (not isinstance(focus, list) or not 1 <= len(focus) <= 5
                    or any(not isinstance(topic, str) or topic != topic.strip()
                           or not _FOCUS.fullmatch(topic) for topic in focus)):
                raise ValueError("entry %d must contain 1 to 5 plain-text focus topics (100 characters each)" % index)
            registry[role][profile] = tuple(focus)
    except (ValueError, RecursionError) as err:
        raise ValueError("%s: %s" % (REGISTRY_FILE, err)) from err
    return registry


def load_specialties(plan_dir):
    """Use the plan-local registry, if present. A symlink cannot register profiles."""
    path = Path(plan_dir) / REGISTRY_FILE
    try:
        if not stat.S_ISREG(path.lstat().st_mode):
            raise ValueError("%s must be a regular file" % REGISTRY_FILE)
        flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
        with os.fdopen(os.open(path, flags), "rb") as handle:
            if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
                raise ValueError("%s must be a regular file" % REGISTRY_FILE)
            text = handle.read(MAX_REGISTRY_BYTES + 1)
        if len(text) > MAX_REGISTRY_BYTES:
            raise ValueError("%s exceeds %d bytes" % (REGISTRY_FILE, MAX_REGISTRY_BYTES))
        return parse_registry(text.decode("utf-8"))
    except FileNotFoundError:
        return BUILTIN_SPECIALTIES
    except (OSError, UnicodeError) as err:
        raise ValueError("%s cannot be read as UTF-8" % REGISTRY_FILE) from err


def _fields(lines, *, defaults=False):
    suffix = " default" if defaults else ""
    headers = {label + suffix: role for role, label in LABELS.items()}
    fields = {}
    seen = set()
    for line in lines:
        if line.startswith("## "):
            break
        key, colon, value = line.partition(":")
        if not colon or key not in headers:
            continue
        role = headers[key]
        if role in seen:
            raise ValueError("duplicate %s field" % key)
        seen.add(role)
        value = value.strip()
        if defaults and value.strip("`").startswith("<"):
            continue
        if role == "builder" and not defaults:
            value = builders.builder_name(value)
        else:
            if value.startswith("`") and value.endswith("`"):
                value = value[1:-1]
        fields[role] = value
    return fields


def ticket_fields(ticket_text):
    """The specialty fields above the first section heading of a ticket."""
    return _fields(ticket_text.splitlines())


def feature_defaults(commands_text):
    """Feature-wide role defaults from commands.md."""
    return _fields(commands_text.splitlines(), defaults=True)


def validate_fields(fields, registry, *, defaults=False):
    """Reject unknown profiles even when a ticket override would hide an invalid default."""
    for role, profile in fields.items():
        if profile == "none" or profile in registry[role]:
            continue
        label = LABELS[role] + (" default" if defaults else "")
        raise ValueError("%s must be %s, or none" % (label, ", ".join(registry[role])))


def resolve_specialties(ticket_text="", *, commands_text="", registry=None):
    """Return effective selections. A ticket override takes priority over its feature default."""
    registry = BUILTIN_SPECIALTIES if registry is None else registry
    explicit = ticket_fields(ticket_text)
    defaults = feature_defaults(commands_text)
    validate_fields(defaults, registry, defaults=True)
    validate_fields(explicit, registry)
    selections = {}
    for role, profile in (defaults | explicit).items():
        if profile == "none":
            continue
        source = "ticket" if role in explicit else "feature"
        reason = ("Selected in the ticket's %s field." if source == "ticket"
                  else "Inherited from the %s default in commands.md.") % LABELS[role]
        selections[role] = Selection(role, profile, registry[role][profile], reason, source)
    return selections


def resolve_ticket_specialties(ticket_path, *, commands_text="", registry=None):
    """Resolve selections from a ticket on disk."""
    ticket_text = Path(ticket_path).read_text(encoding="utf-8") if ticket_path is not None else ""
    return resolve_specialties(ticket_text, commands_text=commands_text, registry=registry)
