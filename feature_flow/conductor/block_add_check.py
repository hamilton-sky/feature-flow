"""Prepare and explicitly approve a named check through Block Flow repair."""

import json
import os
import shlex
import stat
import subprocess
import tempfile
from difflib import unified_diff
from pathlib import Path

from feature_flow.conductor import block_admission as admission, block_repair, block_runtime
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


def _write_draft(path, raw):
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".flow-repair-", delete=False) as stream:
        tmp = Path(stream.name)
        try:
            stream.write(raw)
            stream.close()
            tmp.chmod(stat.S_IMODE(path.stat().st_mode))
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)


def _clear_discarded(c, data, check_id):
    data["next_action"] = c.all["repair_add_check_previous"]
    block_runtime.clear_repair(c)
    block_runtime._save(c, data)
    return "DISCARDED Block Flow check %s" % check_id


def _discard(c, data, check_id, approval, head, path, baseline):
    """Restore our own unchanged draft without touching unrelated work or history."""
    if (approval != c.all.get("repair_flow_verified") or
            approval != c.all.get("repair_add_check_draft", approval)):
        raise Stop("use the reviewed Block Flow draft's exact digest to discard it")
    if (block_runtime._plan_tree(c, baseline, data["path"]) != c.all.get("repair_plan") or
            admission._git(c, "merge-base", "--is-ancestor", baseline, head).returncode):
        raise Stop("cannot identify the Block Flow repair baseline")
    plan = admission.plan_path(c)
    pinned = admission.blobs(c, plan, head)
    if (plan != data["path"] or any(data[key] != value for key, value in admission.pins(pinned).items()) or
            any(pinned[name] != admission._worktree_file(c.top / plan / name) for name in ("commands.md", "spec.md"))):
        raise Stop("cannot discard the Block Flow draft because the pinned plan changed")
    literal = ":(literal)" + path
    modes = admission._git(c, "diff", "--summary", baseline, "--", literal)
    if (admission._git(c, "diff", "--cached", "--quiet", "--", literal).returncode or
            modes.returncode or modes.stdout):
        raise Stop("cannot discard a Block Flow draft with staged or mode changes")
    current = admission._worktree_file(c.top / path)
    original = pinned["flow.json"]
    if current != original:
        if current is None or digest(current) != approval:
            raise Stop("the Block Flow draft changed since review; leave it for manual review")
        try:
            _write_draft(c.top / path, original)
        except OSError as err:
            raise Stop("cannot restore the original Block Flow: %s" % err) from err
    return _clear_discarded(c, data, check_id)


def _draft_diff(path, original, draft):
    lines = unified_diff(original.decode("utf-8").splitlines(keepends=True),
                         draft.decode("utf-8").splitlines(keepends=True), "a/" + path, "b/" + path)
    return "".join(line if line.endswith("\n") else line + "\n\\ No newline at end of file\n" for line in lines)


def _commit_signing(c, path, message):
    """Use Git's signing configuration and defer to ordinary commit when it has active hooks."""
    hooks = ("pre-commit", "prepare-commit-msg", "commit-msg", "post-commit")
    for hook in hooks:
        result = admission._git(c, "rev-parse", "--git-path", "hooks/" + hook)
        if result.returncode:
            raise Stop("cannot locate the repository's commit hooks")
        location = c.top / result.stdout.rstrip("\n")
        if location.is_file() and os.access(location, os.X_OK):
            raise Stop("the repository uses a %s hook. Run git commit --only -m %s -- %s, then retry --approve "
                       "with the reviewed digest" % (hook, shlex.quote(message), shlex.quote(path)))
    sign = admission._git(c, "config", "--type=bool", "--get", "commit.gpgSign")
    if sign.returncode not in (0, 1):
        raise Stop("cannot read Git's commit.gpgSign setting")
    return ["-S"] if sign.stdout.strip() == "true" else []


def _write_commit(c, check_id, head, path, raw, approval):
    """Prepare a commit from the approved bytes and publish only at the expected HEAD."""
    git_dir = git.git_dir(cwd=c.top)
    operations = ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-merge", "rebase-apply", "sequencer")
    if git_dir is None or any((git_dir / name).exists() for name in operations):
        raise Stop("finish the current Git operation before committing the approved Block Flow draft")
    message = "Add approved Block Flow check %s" % check_id
    signing = _commit_signing(c, path, message)
    literal = ":(literal)" + path
    entry = admission._git(c, "ls-tree", head, "--", literal)
    if entry.returncode or not entry.stdout:
        raise Stop("cannot read the Block Flow file mode at the approved baseline")
    mode = entry.stdout.split(None, 1)[0]
    with tempfile.TemporaryDirectory(prefix="feature-flow-index-") as temp:
        env = dict(os.environ, GIT_INDEX_FILE=str(Path(temp) / "index"))

        def run(*args, raw=None):
            result = subprocess.run(
                ["git", "--no-replace-objects", *args], cwd=c.top, env=env, input=raw, capture_output=True,
            )
            if result.returncode:
                raise Stop("cannot create the approved Block Flow commit: %s"
                           % result.stderr.decode("utf-8", "replace").strip())
            return result.stdout.decode("ascii").strip()

        blob = run("hash-object", "-w", "--stdin", raw=raw)
        run("read-tree", head)
        run("update-index", "--cacheinfo", mode, blob, path)
        tree = run("write-tree")
        commit = run("commit-tree", tree, "-p", head, *signing, "-m", message)
    if (admission._worktree_file(c.top / path) != raw or
            admission._git(c, "diff", "--cached", "--quiet", head).returncode or
            set(git.changes(cwd=c.top)) != {path}):
        raise Stop("the checkout changed before the approved Block Flow commit could be published")
    c.all["repair_add_check_commit"] = commit
    c.all["repair_add_check_approved"] = approval
    c.save()
    result = admission._git(c, "update-ref", "-m", message, "HEAD", commit, head)
    if result.returncode:
        raise Stop("cannot publish the approved Block Flow commit at the expected HEAD")
    _sync_index(c, head, commit)


def _sync_index(c, parent, commit):
    if block_runtime._head(c) != commit:
        raise Stop("HEAD moved after the approved Block Flow commit; inspect the checkout before continuing")
    # Git locks the index and carries independent edits forward. A competing edit to the same entry conflicts.
    result = admission._git(c, "read-tree", "-i", "-m", parent, commit)
    if result.returncode:
        raise Stop("cannot update the index for the approved Block Flow commit; retry --approve")


def _recover_index(c, head, baseline, path, approval):
    """Finish the index update if the process stopped just after moving HEAD."""
    literal = ":(literal)" + path
    if (not approval or c.all.get("repair_add_check_approved") != approval or
            c.all.get("repair_add_check_commit") != head or
            admission._git(c, "diff", "--cached", "--quiet", baseline, "--", literal).returncode or
            admission._git(c, "diff", "--cached", "--quiet", "HEAD", "--", ".", ":(exclude,literal)" + path).returncode):
        return False
    _sync_index(c, baseline, head)
    return True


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
        return _discard(c, data, check_id, approval, head, path, pending)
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
        _write_commit(c, check_id, head, path, files["flow.json"], candidate)
    elif c.all.get("repair_add_check_approved") != candidate:
        c.all["repair_add_check_approved"] = candidate
        c.save()
    print("COMMITTED Block Flow check %s" % check_id)
    return c.next()

