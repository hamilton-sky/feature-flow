"""Share block operations and command errors across CLI and MCP."""

from feature_flow.plan import block_catalog
from feature_flow.plan.block_modes import mode_flow


class BlockCommandError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code

    def as_dict(self):
        return {"error": {"code": self.code, "message": str(self)}}


def _lookup(load, code, *args):
    try:
        return load(*args)
    except ValueError as exc:
        raise BlockCommandError(code, str(exc)) from exc


def get_block(type, version=None):
    return _lookup(block_catalog.catalog_get, "unknown_block", type, version or 1)


def get_mode(mode, version=None):
    """A built-in mode as a flow: the version 3 template for version 3, else the frozen version 1 one."""
    if version == 3:
        return _lookup(get_mode_v3, "unknown_mode", mode)
    return _lookup(mode_flow, "unknown_mode", mode)


def get_mode_v3(mode):
    from feature_flow.plan.block_modes_v3 import mode_flow_v3

    return mode_flow_v3(mode)


def book(page=None, version=None):
    """The chapters (version 3 adds the program chapters) or one page; a page id is found in any version's book."""
    from feature_flow.plan import block_book

    if page is None:
        return {"chapters": block_book.chapters(version)}
    return _lookup(block_book.page, "unknown_page", page, version)


def book_markdown(version=None):
    from feature_flow.plan import block_book

    return block_book.render_markdown(*(() if version is None else (version,)))


def validate(flow):
    return _inspect(block_catalog.validate_flow, flow)


def explain(flow):
    return _inspect(block_catalog.explain_flow, flow)


def _inspect(check_flow, flow):
    try:
        return check_flow(flow)
    except block_catalog.BlockValidationUnavailable as exc:
        raise BlockCommandError("validator_unavailable", str(exc)) from exc


def diff(flow):
    """How a flow differs from its mode's template, or the validation result of a flow that is not valid."""
    from feature_flow.plan.block_ratchet import classify

    template_of = get_mode_v3 if isinstance(flow, dict) and flow.get("version") == 3 else mode_flow
    if isinstance(flow, dict) and isinstance(flow.get("flow"), str):
        _lookup(template_of, "no_template", flow["flow"])
    result = validate(flow)
    if result.get("valid") is not True:
        return result
    mode = flow["flow"]
    template = _lookup(template_of, "no_template", mode)
    return {"mode": mode, **classify(template, flow)}


def project_root(directory=None):
    """Resolve a trusted working directory to its Git root, if available."""
    from feature_flow.infra import git

    try:
        top = git.toplevel(cwd=directory)
        return top.resolve() if top else None
    except (OSError, RuntimeError):
        return None


def profiles(top, feature=None):
    """Discover built-in or feature-local profile definitions for plan authoring."""
    import os
    from pathlib import Path
    from feature_flow.infra import state
    from feature_flow.plan import specialties

    registry = specialties.BUILTIN_SPECIALTIES
    if feature is not None:
        if not state.plain_feature(feature):
            raise BlockCommandError("invalid_feature", "The feature must be a plain folder name.")
        if top is None:
            raise BlockCommandError("not_git_repo", "Choose a Git project to inspect its feature profiles.")
        root = Path(top).resolve()
        folder = root / (os.environ.get("FLOW_DIR") or "plans") / feature
        if (folder.resolve() != folder or not folder.is_relative_to(root)
                or not folder.is_dir()):
            raise BlockCommandError("invalid_feature", "Choose an existing feature plan inside the project.")
        try:
            registry = specialties.load_specialties(folder)
        except (ValueError, OSError) as exc:
            raise BlockCommandError("invalid_profiles", str(exc)) from exc
    return {"profiles": [{"role": role, "profile": name, "focus": list(topics),
                          "source": "builtin" if name in specialties.BUILTIN_SPECIALTIES[role] else "plan"}
                         for role, entries in registry.items() for name, topics in sorted(entries.items())]}


def read_evidence(action, top, feature):
    if top is None:
        raise BlockCommandError("not_git_repo", "Run from a Git project or supply its directory at startup.")
    if action == "progress":
        from feature_flow.plan.block_progress import collect

        return _lookup(collect, "invalid_feature", top, feature)

    from feature_flow.plan import block_history

    read = block_history.replay if action == "replay" else block_history.consultations
    return _lookup(read, "invalid_feature", top, feature)


def drive_status(top, feature):
    """Where a `drive` run is, from its progress log and handoff file only; the session token never leaves."""
    import os
    import re
    from pathlib import Path

    from feature_flow.infra import state

    if top is None:
        raise BlockCommandError("not_git_repo", "Run from a Git project or supply its directory at startup.")
    if not state.plain_feature(feature):
        raise BlockCommandError("invalid_feature", "The feature must be a plain folder name.")
    folder = Path(top) / state.STATE_DIR

    def regular(name):
        path = folder / name
        return path if path.is_file() and not path.is_symlink() else None

    def tail(path):
        try:
            with open(str(path), "rb") as handle:
                handle.seek(0, os.SEEK_END)
                handle.seek(max(0, handle.tell() - 65536))
                data = handle.read()
        except OSError:
            return ""
        return data.decode("utf-8", errors="replace")

    log = regular("progress-%s.log" % feature)
    lines = [line for line in tail(log).splitlines() if line.strip()] if log else []
    if log and lines and log.stat().st_size > 65536:
        lines = lines[1:]  # the first line of the tail may be cut
    progress = [line for line in lines if line.split(" ", 2)[1:2] == ["PROGRESS"]][-5:]
    wakes = [line for line in lines if line.split(" ", 2)[1:2] == ["WAKE"]]
    handoff = None
    note = regular("handoff-%s.md" % feature)
    text = ""
    if note:
        try:
            text = note.read_text(encoding="utf-8", errors="replace")
        except OSError:
            text = ""
    token = re.search(r"(?m)^## Resume\n+.*?\bFLOW_SESSION=(\S+)", text)
    sections = {}
    name = None
    for line in text.splitlines():
        if line.startswith("## "):
            name = line[3:].strip()
            sections[name] = []
        elif name is not None:
            sections[name].append(line)
    if text:
        def part(title):
            return "\n".join(sections.get(title, [])).strip()

        updated = re.search(r"(?m)^Updated: (.*)$", text)
        handoff = {"updated": updated.group(1).strip() if updated else "", "last_wake": part("Last wake"),
                   "flow_edits": part("Flow edits"), "stands": part("Where the run stands"),
                   "followups": part("Open follow-ups")}

    def clean(value):
        if token:
            value = value.replace(token.group(1), "<session>")
        return re.sub(r"FLOW_SESSION=\S*", "<session>", value)

    return {"feature": feature, "progress": [clean(line) for line in progress],
            "wake": clean(wakes[-1]) if wakes else None,
            "handoff": {key: clean(value) for key, value in handoff.items()} if handoff else None}


def pending(top, feature):
    """What waits for an answer: the decisions and the proposed change, from the feature's recorded progress."""
    return read_evidence("progress", top, feature).get("pending") or {"decisions": [], "change": None}
