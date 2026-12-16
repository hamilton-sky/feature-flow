"""The draft, diff, commit and index helpers a managed repair of flow.json shares (add-check and propose)."""

import os
import shlex
import stat
import subprocess
import tempfile
from difflib import unified_diff
from pathlib import Path

from feature_flow.conductor import block_admission as admission, block_runtime
from feature_flow.conductor.errors import Stop
from feature_flow.infra import git
from feature_flow.infra.block_evidence import digest


def write_draft(path, raw):
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".flow-repair-", delete=False) as stream:
        tmp = Path(stream.name)
        try:
            stream.write(raw)
            stream.close()
            tmp.chmod(stat.S_IMODE(path.stat().st_mode))
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)


def _clear_discarded(c, data, label):
    data["next_action"] = c.all["repair_add_check_previous"]
    block_runtime.clear_repair(c)
    block_runtime._save(c, data)
    return "DISCARDED Block Flow %s" % label


def discard(c, data, label, approval, head, path, baseline):
    """Restore our own unchanged draft without touching unrelated work or history."""
    if (approval != c.all.get("repair_flow_verified") or
            approval != c.all.get("repair_add_check_draft", approval)):
        raise Stop("use the reviewed Block Flow draft's exact digest to discard it")
    if (block_runtime._plan_tree(c, baseline, data["path"]) != c.all.get("repair_plan") or
            admission._git(c, "merge-base", "--is-ancestor", baseline, head).returncode):
        raise Stop("cannot identify the Block Flow repair baseline")
    plan = admission.plan_path(c)
    pinned = admission.blobs(c, plan, head)
    command_path = admission.command_path(c, plan)
    if (plan != data["path"] or any(data[key] != value for key, value in admission.pins(pinned).items()) or
            not all(same_as_committed(c, rel, admission._worktree_file(c.top / rel), pinned[name])
                    for name, rel in (("commands.md", command_path), ("spec.md", plan + "/spec.md")))):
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
            write_draft(c.top / path, _checked_out(c, head, path, original))
        except OSError as err:
            raise Stop("cannot restore the original Block Flow: %s" % err) from err
    return _clear_discarded(c, data, label)


def _checked_out(c, head, path, original):
    """The committed bytes as git's own checkout writes them (core.autocrlf, eol attributes), so the restored
    file is clean to git status on every platform."""
    found = subprocess.run(["git", "--no-replace-objects", "cat-file", "--filters", "%s:%s" % (head, path)],
                           cwd=c.top, capture_output=True, check=False)
    if found.returncode or found.stdout.replace(b"\r\n", b"\n") != original:
        return original
    return found.stdout


def same_as_committed(c, rel, worktree, committed):
    """True when the worktree bytes are the committed bytes, or differ only by git's own line-ending checkout."""
    if worktree == committed:
        return True
    if committed is None:
        return False
    found = subprocess.run(["git", "hash-object", "--no-filters", "--stdin"], cwd=c.top, input=committed,
                           capture_output=True, check=False)
    obj = found.stdout.decode("ascii", "replace").strip() if found.returncode == 0 else ""
    return admission._same_after_eol(c, rel, worktree, committed, obj)


def draft_diff(path, original, draft):
    lines = unified_diff(original.decode("utf-8").splitlines(keepends=True),
                         draft.decode("utf-8").splitlines(keepends=True), "a/" + path, "b/" + path)
    return "".join(line if line.endswith("\n") else line + "\n\\ No newline at end of file\n" for line in lines)


def commit_signing(c, path, message):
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


def write_commit(c, message, head, path, raw, approval, extra=None):
    """Prepare a commit from the approved bytes and publish only at the expected HEAD. `extra` maps new file
    paths (already written to the worktree) to the bytes the commit adds beside `path`."""
    extra = extra or {}
    git_dir = git.git_dir(cwd=c.top)
    operations = ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-merge", "rebase-apply", "sequencer")
    if git_dir is None or any((git_dir / name).exists() for name in operations):
        raise Stop("finish the current Git operation before committing the approved Block Flow draft")
    signing = commit_signing(c, path, message)
    literal = ":(literal)" + path
    entry = admission._git(c, "ls-tree", head, "--", literal)
    if entry.returncode or not entry.stdout:
        raise Stop("cannot read the Block Flow file mode at the approved baseline")
    mode, _, old = entry.stdout.split(None, 3)[:3]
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
        for name in sorted(extra):
            run("update-index", "--add", "--cacheinfo", "100644", run("hash-object", "-w", "--stdin", raw=extra[name]),
                name)
        tree = run("write-tree")
        commit = run("commit-tree", tree, "-p", head, *signing, "-m", message)
    dirty = ({path} if blob != old else set()) | set(extra)
    if (admission._worktree_file(c.top / path) != raw or
            any(admission._worktree_file(c.top / name) != extra[name] for name in extra) or
            admission._git(c, "diff", "--cached", "--quiet", head).returncode or
            set(git.changes(cwd=c.top)) != dirty):
        raise Stop("the checkout changed before the approved Block Flow commit could be published")
    c.all["repair_add_check_commit"] = commit
    c.all["repair_add_check_approved"] = approval
    c.save()
    result = admission._git(c, "update-ref", "-m", message, "HEAD", commit, head)
    if result.returncode:
        raise Stop("cannot publish the approved Block Flow commit at the expected HEAD")
    sync_index(c, head, commit)


def sync_index(c, parent, commit):
    if block_runtime._head(c) != commit:
        raise Stop("HEAD moved after the approved Block Flow commit; inspect the checkout before continuing")
    # Git locks the index and carries independent edits forward. A competing edit to the same entry conflicts.
    result = admission._git(c, "read-tree", "-i", "-m", parent, commit)
    if result.returncode:
        raise Stop("cannot update the index for the approved Block Flow commit; retry --approve")


def recover_index(c, head, baseline, path, approval, extra=()):
    """Finish the index update if the process stopped just after moving HEAD."""
    literal = ":(literal)" + path
    rest = tuple(":(exclude,literal)" + name for name in extra)
    if (not approval or c.all.get("repair_add_check_approved") != approval or
            c.all.get("repair_add_check_commit") != head or
            admission._git(c, "diff", "--cached", "--quiet", baseline, "--", literal).returncode or
            admission._git(c, "diff", "--cached", "--quiet", "HEAD", "--", ".", ":(exclude,literal)" + path,
                       *rest).returncode):
        return False
    sync_index(c, baseline, head)
    return True


