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


def get_block(type):
    return _lookup(block_catalog.catalog_get, "unknown_block", type)


def get_mode(mode):
    return _lookup(mode_flow, "unknown_mode", mode)


def book(page=None):
    from feature_flow.plan import block_book

    return {"chapters": block_book.chapters()} if page is None else _lookup(block_book.page, "unknown_page", page)


def book_markdown():
    from feature_flow.plan import block_book

    return block_book.render_markdown()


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

    if isinstance(flow, dict) and isinstance(flow.get("flow"), str):
        _lookup(mode_flow, "no_template", flow["flow"])
    result = validate(flow)
    if result.get("valid") is not True:
        return result
    mode = flow["flow"]
    template = _lookup(mode_flow, "no_template", mode)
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


def pending(top, feature):
    """What waits for an answer: the decisions and the proposed change, from the feature's recorded progress."""
    return read_evidence("progress", top, feature).get("pending") or {"decisions": [], "change": None}
