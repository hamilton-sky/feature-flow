"""Parallel lanes: tickets whose `Touches:` paths do not overlap, built side by side in git worktrees.

A lane is a worktree in .feature-flow/lanes/<feature>/lane-<k> (git ignores the folder), kept for the
whole feature. Each ticket gets its own branch ff/<feature>/<NN> in a lane. A ticket that passes its
review is merged by the conductor in a third worktree, .feature-flow/lanes/<feature>/integrate, gated
there, and only then fast-forwarded onto the feature branch. The branch is deleted after the merge.
"""

import re
import shutil
import subprocess
from pathlib import Path

from feature_flow.conductor import lane_policy
from feature_flow.conductor.errors import Stop
from feature_flow.conductor.policy import levels
from feature_flow.conductor.settings import MAX_LANES
from feature_flow.conductor.store import RUN_KEYS, Scoped  # re-exported under their old names
from feature_flow.infra.state import STATE_DIR
from feature_flow.plan.commands import paths

LANES_DIR = Path(".feature-flow") / "lanes"
INTEGRATE = "integrate"
# plan files a builder (or the conductor) only appends to: two lanes appending is resolved by keeping both
APPEND_ONLY = ("map.md", "learnings.md", "followups.md", "decisions.md")
WILD = re.compile(r"[*?\[]")
MAX_LANES_PLAN = MAX_LANES


def branch(feature, num):
    return "ff/%s/%s" % (feature, num)


def folder(top, feature):
    return Path(top) / LANES_DIR / feature


def lane_path(top, feature, lane):
    return folder(top, feature) / ("lane-%d" % lane)


def integrate_path(top, feature):
    return folder(top, feature) / INTEGRATE


# ---- footprints ------------------------------------------------------------

def touches(text):
    """The path patterns on the ticket's `Touches:` header line (before its first `## `), split on commas
    and spaces, respecting quoted paths. Backticks are dropped. None when the ticket has no such line."""
    for line in text.split("\n"):
        if line.startswith("## "):
            break
        if line.startswith("Touches:"):
            value = line[len("Touches:"):].replace("`", "")
            return [p[2:] if p.startswith("./") else p for p in paths(value) if p != "—"]
    return None


def literal(pattern):
    """The part of a pattern before its first wildcard: every path it can match starts with it."""
    match = WILD.search(pattern)
    return pattern[:match.start()] if match else pattern


def overlap(first, second):
    """True when two patterns may match a common path. Judged from their literal parts, so it can say yes
    for two patterns that never meet (a safe mistake: the tickets run one after the other), never no for
    two that do."""
    a, b = literal(first), literal(second)
    return a.startswith(b) or b.startswith(a)


def disjoint(first, second):
    return not any(overlap(p, q) for p in first for q in second)


def top_folder(pattern):
    """The first path segment of the pattern's literal part ("" when the pattern starts with a wildcard)."""
    lit = literal(pattern)
    return lit.split("/", 1)[0] if "/" in lit else (lit if lit == pattern else "")


# Only explicit test modules may share tests/ across level 3 tickets. Fixtures, helpers, globs,
# directories and ambiguous paths keep the folder exclusion. Compare names case-insensitively too.
_TEST_MODULE = re.compile(
    r"tests/(?:[A-Za-z0-9_-]+/)*(?:test_[A-Za-z0-9_-]+\.py|[A-Za-z0-9_-]+\.test\.[jt]sx?)"
)


def _shared_folders(first, second):
    mine, theirs = ({top_folder(p) for p in paths} for paths in (first, second))
    if "" in mine or "" in theirs:
        return {""}
    shared = mine & theirs
    if "tests" in shared:
        left, right = ([p for p in paths if top_folder(p) == "tests"] for paths in (first, second))
        if all(_TEST_MODULE.fullmatch(p) for p in left + right) and (
                {p.casefold() for p in left}.isdisjoint(p.casefold() for p in right)):
            shared.remove("tests")
    return shared


def same_folder(first, second):
    """Do the footprints share a folder that rules out a level 3 lease?"""
    return bool(_shared_folders(first, second))


def side_by_side(ticket, running, shared):
    """Use the same conflict rules in the plan preview and the live scheduler."""
    return all(not why_apart(ticket, other, shared) for other in running)


def touches_shared(patterns, shared):
    return any(overlap(p, s) for p in patterns for s in shared)


def why_apart(ticket, other, shared):
    """Why ticket cannot run beside other (each (touches or None, level)), in a few words; "" when it can."""
    mine, level = ticket
    theirs, their_level = other
    if not mine:
        return "it has no Touches: line"
    if touches_shared(mine, shared):
        return "it touches a Shared: path"
    if not theirs:
        return "the other has no Touches: line"
    if touches_shared(theirs, shared):
        return "the other touches a Shared: path"
    for p in mine:
        for q in theirs:
            if overlap(p, q):
                return "both touch %s" % (p if len(literal(p)) >= len(literal(q)) else q)
    if 3 in (level, their_level):
        folders = sorted(_shared_folders(mine, theirs))
        if folders:
            return "level 3 shares %s" % ("the folder %s/" % folders[0] if folders[0] else "a folder")
    return ""


def footprint(text):
    return touches(text), levels.declared(text)[0]


def choose(ready, info, shared, free, running=()):
    """Largest compatible group fitting free lanes. Break ties by ticket order. Search depth is at most four."""
    if free <= 0:
        return []
    best = []

    def visit(group, options):
        nonlocal best
        if len(group) > len(best):
            best = group
        for i, n in enumerate(options):
            if len(best) == free or len(group) + len(options) - i <= len(best):
                break
            rest = [] if len(group) + 1 == free else [
                m for m in options[i+1:] if not why_apart(info[m], info[n], shared)]
            visit(group + [n], rest)

    # Identical footprints conflict with each other and have identical neighbours.
    # Only the first can win a tie in this wave. Reconsider the others next wave.
    first = {}
    for n in ready:
        paths, level = info[n]
        first.setdefault((tuple(paths or ()), level), n)
    visit([], [n for n in first.values() if side_by_side(info[n], running, shared)])
    return best


def plan_width(items, shared=(), cap=MAX_LANES_PLAN):
    """How many of the plan's open tickets can build at once, worked out the way the lanes lease them.

    items: [(number, touches or None, level or 0, [blocking numbers], done)]. Tickets are taken in waves: each
    wave is the largest compatible group of ready tickets, with earlier tickets winning ties.
    Returns (the widest wave, at most cap; [(number, the number it waited for, why)])."""
    info = {n: (t, lvl) for n, t, lvl, _, _ in items}
    blocked = {n: [b for b in bl if b in info] for n, _, _, bl, _ in items}
    done = {n for n, _, _, _, d in items if d}
    left = sorted(n for n in info if n not in done)
    widest, waits = 0, {}
    while left:
        ready = [n for n in left if all(b in done for b in blocked[n])]
        if not ready:
            break  # a cycle or a missing blocker: the ticket check reports it
        wave = choose(ready, info, shared, cap)
        if not wave:
            break
        for n in ready:
            if n not in wave and n not in waits:
                for other in wave:
                    why = why_apart(info[n], info[other], shared)
                    if why:
                        waits[n] = (n, other, why)
                        break
        widest = max(widest, len(wave))
        done.update(wave)
        left = [n for n in left if n not in wave]
    return widest, list(waits.values())


def footprints(graph):
    """Reserve every path of a story, including later tickets, before starting adjacent work."""
    info = {n: footprint(graph.headers[n]) for n in graph.order}
    members = {}
    for num, name in graph.story.items():
        members.setdefault(name, []).append(num)
    for numbers in members.values():
        paths = [info[n][0] for n in numbers]
        scope = list(dict.fromkeys(p for group in paths for p in group)) if all(paths) else None
        level = max(info[n][1] or 0 for n in numbers)
        for n in numbers:
            info[n] = scope, level
    return info


def schedule(g, commands, cwd, env, wide, shared, plan_dir):
    """Current cohort, distinct from peak width. An active lease still appears open in the main tree."""
    ready = [n for n in g.order if g.stat[n] == "open" and not g.blockers(n)]
    info = footprints(g)
    try:
        count, held, reason = lane_policy.preview(commands, cwd, env, wide, len(set(g.story.values())) == 1, plan_dir)
    except (Stop, ValueError) as error:
        count, held, reason = 0, [], "cannot start: " + str(error)
    running = [info.get(n, (None, 0)) for n in held]
    ready = [n for n in ready if n not in held]
    compatible = choose(ready, info, shared, MAX_LANES, running)
    free = count - len(held)
    starts = choose(ready, info, shared, free, running) if free < len(compatible) else compatible
    return ready, compatible, starts, reason


# ---- git in another folder -------------------------------------------------

def git_in(cwd, *args, check=True):
    result = subprocess.run(["git"] + list(args), cwd=str(cwd), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            universal_newlines=True)
    if check and result.returncode != 0:
        raise RuntimeError("git %s failed in %s: %s" % (" ".join(args), cwd, result.stderr.strip()))
    return result


def ensure(top, path):
    """Create the worktree at path, detached at the main worktree's HEAD, unless it is there.
    Returns True when it was created now."""
    if (path / ".git").exists():
        return False
    base = Path(top) / LANES_DIR
    base.mkdir(parents=True, exist_ok=True)
    ignore = base / ".gitignore"
    if not ignore.is_file():
        ignore.write_text("*\n", encoding="utf-8")
    if path.exists():
        raise RuntimeError("%s is in the way of a lane: it exists but is not a worktree" % path)
    git_in(top, "worktree", "add", "-q", "--detach", str(path), "HEAD")
    return True


def is_worktree(top, path):
    """True when git lists path as one of the repository's worktrees."""
    out = git_in(top, "worktree", "list", "--porcelain", check=False).stdout
    want = Path(path).resolve()
    for line in out.splitlines():
        if line.startswith("worktree ") and Path(line[len("worktree "):]).resolve() == want:
            return True
    return False


def _gate_artifact(top, feature, path, entry):
    """Only the generated ignore rule and a link to an archived attempt belong to the conductor."""
    if not entry.startswith("!! "):
        return False
    relative = Path(entry[3:])
    log = "gate-%s.log" % feature
    item = path / relative
    try:
        if relative == STATE_DIR / ".gitignore" and not item.is_symlink():
            return item.read_bytes() in (b"*\n", b"*\r\n")
        if relative == STATE_DIR / log:
            archive = Path(top) / STATE_DIR / "gate-attempts" / (log + ".d")
            return any(item.samefile(attempt) for attempt in archive.glob("*.log"))
    except OSError:
        pass
    return False


def lane_problems(top, feature):
    """Check all worktrees before removing any. Ignored files can be user-owned too."""
    problems = []
    root = folder(top, feature)
    if not root.is_dir():
        return problems
    for path in sorted(root.iterdir()):
        if not path.is_dir():
            continue
        if not is_worktree(top, path):
            problems.append("%s is not a worktree of this repository: move it out of %s" % (path, root))
            continue
        status = git_in(path, "status", "--porcelain", "--untracked-files=all", "--ignored", check=False)
        if status.returncode:
            problems.append("cannot check %s: %s" % (path, status.stderr.strip()))
            continue
        entries = [line for line in status.stdout.splitlines() if not _gate_artifact(top, feature, path, line)]
        dirty = [line[3:] for line in entries if not line.startswith("!! ")]
        ignored = sorted({line[3:].split("/")[0] for line in entries if line.startswith("!! ")})
        if dirty:
            problems.append("lane %s has uncommitted work (%s): save it outside the worktree first"
                            % (path, ", ".join(dirty[:5])))
        if ignored:
            problems.append("lane %s contains ignored files under %s. Preserve these outside the lane and retry. "
                            "Use one lane for a fresh run if setup creates ignored outputs"
                            % (path, ", ".join(ignored[:5])))
    return problems


def remove_all(top, feature):
    """Remove the feature's lane and integration worktrees through git. Returns
    their names. A folder there that git does not list as a worktree is left where it is, and a worktree git
    refuses to remove raises RuntimeError: nothing is deleted that git cannot vouch for."""
    problems = lane_problems(top, feature)
    if problems:
        raise RuntimeError("; ".join(problems))
    gone = []
    root = folder(top, feature)
    if root.is_dir():
        for path in sorted(root.iterdir()):
            if not path.is_dir() or not is_worktree(top, path):
                continue
            git_in(top, "worktree", "remove", str(path))
            gone.append(path.name)
        for marker in root.glob("*.ready"):  # the lane scheduler's own setup markers
            if marker.is_file() and not (root / marker.stem).exists():
                marker.unlink()
        try:
            root.rmdir()
        except OSError:
            pass
    return gone


def branches(top, feature, nums=None):
    """The feature's ticket branches, ff/<feature>/<NN>: only names whose last part is a ticket number (one of
    nums when given), so a branch of the user's own such as ff/<feature>/research is never one of them."""
    out = git_in(top, "for-each-ref", "--format=%(refname:short)", "refs/heads/ff/%s/" % feature, check=False).stdout
    prefix = "ff/%s/" % feature
    found = []
    for line in out.splitlines():
        name = line.strip()
        rest = name[len(prefix):] if name.startswith(prefix) else ""
        if rest.isdigit() and (nums is None or rest in nums):
            found.append(name)
    return found


def delete_owned(top, name, expected):
    """Remove only an unused local ref still pointing at the recorded tip. Git compares it under lock."""
    if not expected:
        return False
    ref = "refs/heads/" + name
    trees = git_in(top, "worktree", "list", "--porcelain", check=False)
    if trees.returncode or "branch " + ref in trees.stdout.splitlines():
        return False
    return git_in(top, "update-ref", "--no-deref", "-d", ref, expected, check=False).returncode == 0


# ---- the merge -------------------------------------------------------------

def unmerged(cwd):
    return [p for p in git_in(cwd, "diff", "--name-only", "--diff-filter=U").stdout.splitlines() if p.strip()]


def stage(cwd, number, path):
    result = subprocess.run(["git", "show", ":%d:%s" % (number, path)], cwd=str(cwd),
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return result.stdout if result.returncode == 0 else b""


def resolve_appends(cwd, plan):
    """Resolve a conflicted merge in cwd when every conflict is in the plan's append-only files and both
    sides only appended: keep the feature branch's lines, then the ticket's new lines. Returns the paths it
    could not resolve this way (empty when all are resolved and staged)."""
    allowed = {"%s/%s" % (plan, name) for name in APPEND_ONLY}
    paths = unmerged(cwd)
    left = [p for p in paths if p not in allowed]
    if left:
        return left
    for path in paths:
        base, ours, theirs = stage(cwd, 1, path), stage(cwd, 2, path), stage(cwd, 3, path)
        if not ours.startswith(base) or not theirs.startswith(base):
            return [path]
        if ours and not ours.endswith(b"\n"):
            ours += b"\n"
        (Path(cwd) / path).write_bytes(ours + theirs[len(base):])
        git_in(cwd, "add", "--", path)
    return []
