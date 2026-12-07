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


def validate(flow):
    return _inspect(block_catalog.validate_flow, flow)


def explain(flow):
    return _inspect(block_catalog.explain_flow, flow)


def _inspect(check_flow, flow):
    try:
        return check_flow(flow)
    except block_catalog.BlockValidationUnavailable as exc:
        raise BlockCommandError("validator_unavailable", str(exc)) from exc


def project_root(directory=None):
    """Resolve a trusted working directory to its Git root, if available."""
    from feature_flow.infra import git

    try:
        top = git.toplevel(cwd=directory)
        return top.resolve() if top else None
    except (OSError, RuntimeError):
        return None


def read_evidence(action, top, feature):
    if top is None:
        raise BlockCommandError("not_git_repo", "Run from a Git project or supply its directory at startup.")
    if action == "progress":
        from feature_flow.plan.block_progress import collect

        return _lookup(collect, "invalid_feature", top, feature)

    from feature_flow.plan import block_history

    read = block_history.replay if action == "replay" else block_history.consultations
    return _lookup(read, "invalid_feature", top, feature)
