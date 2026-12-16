"""Revision comparisons shared by the main, lane and integration workspaces."""

from feature_flow.infra import git


def changed_files(ws, base, head="HEAD"):
    """Repository-relative names outside the workspace plan. Unknown ranges run all path checks."""
    if not base:
        return None
    return git.diff_names(base, head, ws.plan.as_posix(), cwd=getattr(ws, "folder", None))
