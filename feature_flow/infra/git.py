"""The few git calls the conductor needs, each one an argument list, never a shell string."""

import hashlib
import os
import subprocess
import tempfile
from pathlib import Path


def _git(*args, check=True, cwd=None):
    result = subprocess.run(["git"] + list(args), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            universal_newlines=True, cwd=cwd)
    if check and result.returncode != 0:
        raise RuntimeError("git %s failed: %s" % (" ".join(args), result.stderr.strip()))
    return result


def show_text(revision_path, cwd=None):
    """`git show <rev>:<path>` decoded as UTF-8 (the platform's default encoding is not what a ticket is written in)."""
    result = subprocess.run(["git", "show", revision_path], stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=cwd)
    if result.returncode != 0:
        raise RuntimeError("git show %s failed: %s" % (revision_path, result.stderr.decode("utf-8", "replace").strip()))
    return result.stdout.decode("utf-8", "replace").replace("\r\n", "\n")


def git_dir(cwd=None):
    result = _git("rev-parse", "--absolute-git-dir", check=False, cwd=cwd)
    if result.returncode != 0:
        return None
    return Path(result.stdout.strip())


def toplevel(cwd=None):
    result = _git("rev-parse", "--show-toplevel", check=False, cwd=cwd)
    if result.returncode != 0 or not result.stdout.strip():
        return None
    return Path(result.stdout.strip())


def project_root(directory=None):
    """Resolve a trusted working directory to its Git root, if available."""
    try:
        top = toplevel(cwd=directory)
        return top.resolve() if top else None
    except (OSError, RuntimeError):
        return None


def head(cwd=None):
    return _git("rev-parse", "HEAD", cwd=cwd).stdout.strip()


def commit_sha(rev, cwd=None):
    """The full sha of the commit rev names, or None when it names none."""
    result = _git("rev-parse", "--verify", "-q", "%s^{commit}" % rev, check=False, cwd=cwd)
    return result.stdout.strip() if result.returncode == 0 and result.stdout.strip() else None


def is_ancestor(older, newer, cwd=None):
    """True when commit older is newer or one of its ancestors."""
    return _git("merge-base", "--is-ancestor", older, newer, check=False, cwd=cwd).returncode == 0


def binary_diff(before, after, exclude, cwd=None):
    """A patch representing the full tree difference outside one repo-relative path."""
    result = subprocess.run(["git", "diff", "--binary", "--no-relative", "--no-renames", "--no-ext-diff", "--no-textconv",
                             before, after, "--", ":/", ":(top,exclude,literal)%s" % exclude],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=cwd)
    if result.returncode:
        raise RuntimeError(result.stderr.decode("utf-8", "replace").strip())
    return result.stdout


def commit_patch(parent, patch, message, cwd=None):
    """Try a patch in a temporary index and return its new commit without moving any branch."""
    if not patch:
        return parent
    with tempfile.TemporaryDirectory(prefix="flow-index-") as folder:
        env = dict(os.environ, GIT_INDEX_FILE=str(Path(folder) / "index"))

        def run(*args, data=None):
            result = subprocess.run(["git", *args], input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                    env=env, cwd=cwd)
            if result.returncode:
                raise RuntimeError(result.stderr.decode("utf-8", "replace").strip())
            return result.stdout.decode("ascii").strip()

        run("read-tree", parent)
        run("apply", "--cached", "--3way", "--whitespace=nowarn", data=patch)
        tree = run("write-tree")
        if tree == _git("rev-parse", parent + "^{tree}", cwd=cwd).stdout.strip():
            return parent
        return run("commit-tree", tree, "-p", parent, "-F", "-", data=message.encode("utf-8"))


def diff_scope(exclude):
    """Include siblings from a nested working directory. Only the plan is relative to cwd."""
    return [":/", ":(exclude,literal)%s" % exclude]


def diff_size(base, head, exclude, cwd=None):
    """(files, lines, binary) of the diff base..head outside the exclude path: the changed paths, the
    added plus removed lines of the text files, and whether any file is binary (`-` counts in numstat).
    Renames are off so a renamed file is one delete plus one add whatever `diff.renames` says."""
    out = _git("diff", "--numstat", "--no-relative", "--no-renames", base, head, "--", *diff_scope(exclude),
               cwd=cwd).stdout
    files, lines, binary = 0, 0, False
    for line in out.splitlines():
        if not line.strip():
            continue
        added, removed = line.split("\t", 2)[:2]
        files += 1
        if added == "-" or removed == "-":
            binary = True
        else:
            lines += int(added) + int(removed)
    return files, lines, binary


def changed_paths(base, head, cwd=None, *, exclude=None):
    """Optionally filtered, repository-relative paths. A move contributes both names, including all whitespace."""
    args = ["git", "diff", "--name-only", "-z", "--no-relative", "--no-renames", base, head, "--"]
    if exclude is not None:
        args.extend(diff_scope(exclude))
    result = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=cwd)
    if result.returncode:
        raise RuntimeError("git diff failed: " + result.stderr.decode("utf-8", "replace").strip())
    return [os.fsdecode(path) for path in result.stdout.split(b"\0") if path]


def diff_names(base, head, exclude, cwd=None):
    """The paths changed in base..head outside the exclude path, renames off as in diff_size."""
    return changed_paths(base, head, cwd, exclude=exclude)


# the installer's record of what it wrote: the paths, and the sha256 of each as it wrote it
INSTALLED = Path(".feature-flow") / "installed.txt"
HASHES = Path(".feature-flow") / "installed.sha256"
MANIFEST = Path(".feature-flow") / "install-manifest.json"


def _read_lines(path):
    try:
        return path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return []


def changes(cwd=None):
    """Every changed path, untracked files included, as `git status --porcelain` sees them, except
    feature-flow's own install: a file still exactly as the installer wrote it, an untracked file it
    lists without a hash (an install from before it kept hashes), and its two record files, which every
    install rewrites; and untracked Python bytecode, which the flow's own Python runs leave behind."""
    listed, hashes = set(), {}
    top = toplevel(cwd=cwd)
    if top is not None:
        listed = set(_read_lines(top / INSTALLED))
        for line in _read_lines(top / HASHES):
            digest, _, name = line.partition("  ")
            hashes[name] = digest
    entries = _git("status", "--porcelain", "-z", "-uall", cwd=cwd).stdout.split("\0")
    found = []
    i = 0
    while i < len(entries):
        entry = entries[i]
        i += 1
        if len(entry) < 4:
            continue
        code, path = entry[:2], entry[3:]
        if code[0] in "RC":
            i += 1  # the rename's source path follows
        if path in (INSTALLED.as_posix(), HASHES.as_posix(), MANIFEST.as_posix()):
            continue
        if path in hashes:
            # only a worktree change: a staged version would ride along in the next commit
            if (code[0] in " ?" and code[1] != "T" and top is not None and not (top / path).is_symlink()
                    and _sha256(top / path) == hashes[path]):
                continue
        elif code == "??" and (path in listed or _bytecode(path)):
            continue
        found.append(path)
    return found


def _sha256(path):
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def _bytecode(path):
    return path.endswith(".pyc") or "__pycache__/" in "/" + path


def is_clean(cwd=None):
    return not changes(cwd=cwd)


def tracked_clean(cwd=None):
    """No change to a tracked file, in the worktree or the index."""
    return (_git("diff", "--quiet", check=False, cwd=cwd).returncode == 0
            and _git("diff", "--cached", "--quiet", check=False, cwd=cwd).returncode == 0)


def undo_tracked(patch, cwd=None):
    """Save one recoverable patch and reverse only those edits. A single patch cannot preserve
    different staged and unstaged versions, so leave both in place for the operator."""
    staged = _git("diff", "--cached", "--quiet", check=False, cwd=cwd).returncode
    unstaged = _git("diff", "--quiet", check=False, cwd=cwd).returncode
    if staged not in (0, 1) or unstaged not in (0, 1):
        raise RuntimeError("cannot inspect the index and working tree")
    if staged and unstaged:
        raise RuntimeError("cannot safely undo staged and unstaged changes together. save both versions first")
    names = _git("diff", "--name-only", "HEAD", cwd=cwd).stdout.split("\n")
    diff = subprocess.run(["git", "diff", "--binary", "--no-ext-diff", "--no-textconv", "--no-renames", "HEAD"],
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=cwd)
    if diff.returncode or not diff.stdout:
        raise RuntimeError("cannot capture the tracked changes as a patch")
    target = (Path(cwd) / patch if cwd is not None else Path(patch)).absolute()
    with target.open("xb") as saved:
        saved.write(diff.stdout)
    # Refuse a changed index or a patch that no longer applies. Never reset unrelated changes.
    _git("apply", "--reverse", *(["--index"] if staged else []), str(target), cwd=toplevel(cwd))
    return [name for name in names if name]


def commit_paths(paths, message, cwd=None):
    """Commit these paths only, whatever else is staged."""
    paths = [str(p) for p in paths]
    if _git("add", "--", *paths, check=False, cwd=cwd).returncode != 0:
        return False
    return _git("commit", "-q", "-m", message, "--", *paths, check=False, cwd=cwd).returncode == 0


def commit_file(path, message, cwd=None):
    if _git("add", "--", str(path), check=False, cwd=cwd).returncode != 0:
        return False
    return _git("commit", "-q", "-m", message, check=False, cwd=cwd).returncode == 0


def as_stored(file, raw):
    """The bytes git stores for a worktree file: CRLF made LF only when git's own clean step (core.autocrlf, an eol
    attribute) gives exactly that blob, so a Windows checkout reads like the commit and nothing else changes."""
    if raw is None or b"\r\n" not in raw:
        return raw
    plain = raw.replace(b"\r\n", b"\n")
    file = Path(file)
    cleaned = subprocess.run(["git", "hash-object", "--", file.name], cwd=file.parent, capture_output=True, check=False)
    lf = subprocess.run(["git", "hash-object", "--no-filters", "--stdin"], cwd=file.parent, input=plain,
                        capture_output=True, check=False)
    if cleaned.returncode or lf.returncode or cleaned.stdout.strip() != lf.stdout.strip():
        return raw
    return plain
