"""The one place a draft plan is edited: which folder is the draft, the freeze rule, the lock and the stale-write check.

The mode-fit command and the plan's approval path ask this module to write; none of them locks, compares
digests or decides what is frozen on its own. A draft lives in `.skywrights/state/draft/<feature>`; once
`<plans>/<feature>` holds tickets the plan is accepted and its draft can no longer be edited (a re-plan edits the
accepted plan through the planner). Inside the plan lock the write re-checks the draft's digest against the one the
caller read, so a writer that lost a race writes nothing. An approval receipt is never deleted by an edit: the new
digest no longer matches it, so `plan_approval.check` refuses the draft until the edited Plan is approved again.
"""
import contextlib
import os
from pathlib import Path

from skywrights.infra import envvars, plan_approval, plan_lock
from skywrights.plan import tickets

FROZEN = "the plan is accepted, so its draft is kept as approved: change it with a re-plan"
NO_DRAFT = "there is no draft folder to write into"
STALE_SOURCE = "the brainstorm changed since it was read. Refresh the page and try again"


class Frozen(ValueError):
    pass


class NoDraft(ValueError):
    pass


class Stale(ValueError):
    pass


def folders(top, feature, environ=None):
    """(the draft plan's folder or None, the accepted plan's folder or None)."""
    environ = os.environ if environ is None else environ
    draft = Path(top) / ".skywrights" / "state" / "draft" / feature
    plan = Path(top) / (envvars.get("dir", environ=environ) or "plans") / feature
    return tuple(folder if tickets.ticket_folder(folder, environ).is_dir() else None for folder in (draft, plan))


def locate(folder):
    """(top, feature) when the folder is a draft in the state folder, else None."""
    folder = Path(folder)
    if len(folder.parts) < 4 or folder.parts[-4:-1] != (".skywrights", "state", "draft"):
        return None
    return folder.parents[3], folder.name


def _put(writes):
    """Write every file or none of them: each goes to a temporary name first, then replaces its target."""
    staged = []
    try:
        for path, data in writes.items():
            temp = path.with_name(path.name + ".tmp")
            temp.write_bytes(data)
            staged.append((temp, path))
        for temp, path in staged:
            os.replace(str(temp), str(path))
    finally:
        for temp, _ in staged:
            if temp.exists():
                temp.unlink()


def commit(folder, writes, expected=None, approval=None, held=False, environ=None):
    """Write {path: bytes} into a draft; True when written, False when an approval had already applied them.

    `expected` is the draft's digest when the caller read it: a different digest inside the lock is a stale write.
    `approval` is a live-page approval, whose own digest plays that part. `held` says the caller holds the plan lock.
    """
    folder = Path(folder)
    where = locate(folder)
    with contextlib.ExitStack() as stack:
        if where:
            if not held:
                stack.enter_context(plan_lock.lock(*where))
            if folder.is_symlink() or not folder.is_dir():
                raise NoDraft(NO_DRAFT)
            if folders(*where, environ)[1]:
                raise Frozen(FROZEN)
        if approval is not None:
            if plan_approval.applied(folder, approval, plan_approval.digest(folder, folder.name)):
                return False
            try:
                plan_approval.apply(folder, approval, writes)
            except ValueError as err:
                if str(err) == plan_approval.STALE:
                    raise Stale(str(err))
                raise
            return True
        if expected is not None and plan_approval.digest(folder, folder.name) != expected:
            raise Stale(plan_approval.STALE)
        _put(writes)
        return True


def commit_source(top, feature, path, new, expected_text, held=False):
    """Replace the brainstorm file when it still holds the text the change was computed from."""
    path = Path(path)
    with contextlib.ExitStack() as stack:
        if not held:
            stack.enter_context(plan_lock.lock(top, feature))
        if path.read_text(encoding="utf-8", errors="replace") != expected_text:
            raise Stale(STALE_SOURCE)
        temp = path.with_name(path.name + ".tmp")
        try:
            temp.write_text(new, encoding="utf-8")
            os.replace(str(temp), str(path))
        finally:
            if temp.exists():
                temp.unlink()
