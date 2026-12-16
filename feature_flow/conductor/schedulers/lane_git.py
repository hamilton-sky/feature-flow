"""Git transitions for a lane. Preserve edits and use the commit the conductor recorded."""

from feature_flow.conductor import lanes
from feature_flow.conductor.errors import Stop
from feature_flow.infra import git
from feature_flow.plan import tickets


def require_clean(where):
    dirty = git.changes(cwd=where)
    if dirty or not git.tracked_clean(cwd=where):
        raise Stop("the worktree %s is not clean: %s. save the changes before retrying"
                   % (where.resolve(), " ".join(dirty[:5]) or "tracked changes"))


def prepare_branch(ws, path, head):
    """A failed smoke check leaves a branch without a phase. Reuse only that exact clean checkout."""
    require_clean(ws.folder)
    name = lanes.branch(ws.feature, tickets.number(path))
    if ws.get("owned_branch"):
        ref = git._git("symbolic-ref", "-q", "HEAD", check=False, cwd=ws.folder).stdout.strip()
        if (ws.get("phase") or ws.get("owned_branch") != name or ws.get("branch_tip") != head
                or ref != "refs/heads/" + name or git.head(cwd=ws.folder) != head):
            raise Stop("lane %d changed after an incomplete lease. inspect %s before reset" % (ws.lane, ws.folder))
    else:
        try:
            lanes.git_in(ws.folder, "checkout", "-q", "--no-overwrite-ignore", "-b", name, head)
        except RuntimeError as err:
            raise Stop("cannot put lane %d on a branch for %s: %s" % (ws.lane, tickets.name(path), err))
    ws.st.clear()
    ws.st.update({"owned_branch": name, "branch_tip": head})
    ws.save()


def approved_tip(name, tip, *, allow_deleted=False):
    current = git.commit_sha("refs/heads/" + name)
    if not tip or (current != tip and not (allow_deleted and current is None)):
        raise Stop("ticket branch %s changed after review. expected %s, found %s. preserve both commits and "
                   "review the changes before continuing" % (name, tip or "unknown", current or "missing"))
    return tip


def merge_in_place(ws, tip, head, message):
    """Try the approved commit on the feature head. Only undo a conflict from this invocation."""
    where = ws.folder
    require_clean(where)
    try:
        git._git("checkout", "-q", "--no-overwrite-ignore", "--detach", head, cwd=where)
    except RuntimeError as err:
        raise Stop("cannot prepare the %s worktree: %s" % (where.resolve(), err))
    result = git._git("merge", "--no-overwrite-ignore", "--no-ff", "--no-edit", "-m", message, tip,
                      check=False, cwd=where)
    if result.returncode == 0:
        return None, ""
    left = lanes.resolve_appends(where, ws.plan.as_posix()) if lanes.unmerged(where) else ["(git merge failed)"]
    if not left and git._git("commit", "-q", "--no-edit", check=False, cwd=where).returncode == 0:
        ws.log("MERGE-APPENDS")
        return None, ""
    git._git("merge", "--abort", check=False, cwd=where)
    return "it conflicted with the feature branch", (
        "git merge reported conflicts in: %s\n%s" % (", ".join(left), (result.stdout + result.stderr).strip()))
