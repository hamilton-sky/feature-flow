"""Prepare and explicitly approve a named check through Block Flow repair."""

import json

from feature_flow.conductor import block_admission as admission, block_repair, block_runtime
from feature_flow.conductor.block_commit import (
    discard as _discard, draft_diff as _draft_diff, recover_index as _recover_index, sync_index as _sync_index,
    write_commit, write_draft as _write_draft,
)
from feature_flow.conductor.errors import Stop
from feature_flow.infra import git
from feature_flow.infra.block_evidence import digest


def _check_draft(c, files, check_id, reason):
    reason = reason.strip()
    if not reason or len(reason) > 4096 or not reason.isprintable():
        raise Stop("provide a single-line --reason of 1 to 4096 characters for the new check")
    flow = json.loads(files["flow.json"])
    ids = {step["id"] for step in flow["steps"]}
    ident = check_id
    suffix = 1
    while ident in ids:
        suffix += 1
        label = "-%d" % suffix
        ident = check_id[:64 - len(label)] + label
    owner = next(step for step in flow["steps"] if step["id"] == "build-approved")
    owner["inputs"]["then"].append(ident)
    flow["steps"].append({
        "id": ident, "type": "run_check", "version": 1, "inputs": {"check_id": check_id},
        "needs": ["tickets"], "reason": reason,
    })
    raw = (json.dumps(flow, indent=2, ensure_ascii=True) + "\n").encode("utf-8")
    admission.admit(c, {**files, "flow.json": raw}, block_runtime._head(c))
    return raw


def add_check(c, check_id, reason="", *, approval=None, discard=False):
    """Prepare or explicitly approve a one-check repair under the trusted conductor lock."""
    block_runtime._trusted(c)
    data = block_runtime.active(c)
    if data is None:
        raise Stop("start the approved Block Flow before adding a check")
    c.check_owner()
    pending = c.all.get("repair_sha")
    if not pending:
        approved = block_runtime._pinned(c, data)
        for row in approved.checks:
            if row["check_id"] != check_id:
                continue
            if row["boundary"] == "feature":
                return "ALREADY scheduled Block Flow check %s" % check_id
            raise Stop("Block Flow check %s is already scheduled for ticket %s; each binding can be used once"
                       % (check_id, row["ticket"]))
        if approval is not None:
            raise Stop("no reviewed Block Flow check addition is pending")
        if check_id not in approved.commands:
            raise Stop("Block Flow check %s is not registered in the frozen commands.md" % check_id)
    elif c.all.get("repair_add_check") != check_id:
        raise Stop("another Block Flow repair is pending")
    if not c.get("owner"):
        raise Stop("start a session before adding a Block Flow check")
    if c.lane_sched().busy_lanes() or c.all.get("phase", "") not in ("", "build", "ask"):
        raise Stop("finish the busy lanes or pending phase before adding a Block Flow check")
    if c.get("restore") or c.get("batch_restore"):
        raise Stop("restore the conductor checkout before adding a Block Flow check")

    head = block_runtime._head(c)
    path = data["path"] + "/flow.json"
    if discard:
        return _discard(c, data, "check %s" % check_id, approval, head, path, pending)
    staged = admission._git(c, "diff", "--cached", "--quiet")
    if staged.returncode and not _recover_index(c, head, pending, path, approval):
        raise Stop("finish staged changes before adding a Block Flow check")
    dirty = git.changes(cwd=c.top)
    if not pending and dirty:
        raise Stop("commit or stash the current work before adding a Block Flow check")
    if not pending or (pending == head and not dirty):
        if pending:
            block_runtime._pinned(c, data)
            if block_runtime._plan_tree(c, pending, data["path"]) != c.all.get("repair_plan"):
                raise Stop("cannot identify the Block Flow repair baseline")
        if approval is not None:
            raise Stop("no reviewed Block Flow check addition is pending")
        baseline = admission.blobs(c, data["path"], head, match_worktree=True)
        raw = _check_draft(c, baseline, check_id, reason)
        if pending and c.all.get("repair_add_check_draft", digest(raw)) != digest(raw):
            raise Stop("retry the interrupted draft with the same reason")
        block_repair.repair_prompt(c, data, None, check_id=check_id, draft_digest=digest(raw))
        try:
            _write_draft(c.top / path, raw)
        except OSError as err:
            raise Stop("cannot write the Block Flow repair draft: %s" % err) from err

    _, files, added = block_repair._repair_candidate(c, data, draft=True)
    if len(added) != 1 or added[0]["check_id"] != check_id or added[0]["boundary"] != "feature":
        raise Stop("another Block Flow repair is pending")
    if not added[0]["reason"].isprintable():
        raise Stop("provide a single-line reason in the Block Flow draft")
    if reason.strip() and reason.strip() != added[0]["reason"]:
        raise Stop("this check has a pending draft with a different reason; review or discard that draft first")
    summary = admission._git(c, "diff", "--summary", pending or head, "--", ":(literal)" + path)
    if summary.returncode or summary.stdout:
        raise Stop("the Block Flow repair must preserve the file's mode")
    candidate = admission.pins(files)["flow_digest"]
    if approval is None:
        if c.all.get("repair_add_check_draft", candidate) != candidate:
            raise Stop("the managed Block Flow draft changed; restore the generated draft before continuing")
        baseline = admission.blobs(c, data["path"], c.all["repair_sha"])
        diff = _draft_diff(path, baseline["flow.json"], files["flow.json"])
        summary = block_repair.repair_check(c, data, check_id=check_id) if c.all.get("repair_flow_verified") != candidate else (
            "OK repair check of %s\nAdd %s (%s): %s" % (
                c.feature, added[0]["id"], check_id, added[0]["reason"],
            )
        )
        if c.all.get("repair_flow_verified") != candidate:
            raise Stop("the Block Flow draft changed during review; show the diff again")
        return "%s\n%sAPPROVAL %s" % (summary, diff, candidate)

    if approval != candidate or c.all.get("repair_flow_verified") != candidate:
        raise Stop("the Block Flow draft changed since review; show the diff again before approving or discarding")
    if head != pending:
        # Resume an approved commit after interruption without creating another commit.
        block_repair._repair_candidate(c, data, draft=False)
    if head == pending:
        write_commit(c, "Add approved Block Flow check %s" % check_id, head, path, files["flow.json"], candidate)
    elif c.all.get("repair_add_check_approved") != candidate:
        c.all["repair_add_check_approved"] = candidate
        c.save()
    print("COMMITTED Block Flow check %s" % check_id)
    return c.next()

