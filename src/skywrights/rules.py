"""The rules about files and the plan. Everything here is read from Git as text. Nothing of the change is run."""

import fnmatch
import re
from dataclasses import dataclass, field

from skywrights import weaken
from skywrights.repo import COMMANDS, names, settings

PASS, FIX, NEEDS = "pass", "fix it", "needs you"
PLAN = re.compile(r"(?m)^Plan:[ \t]*`?(skywrights/plans/[\w./-]+\.md)`?[ \t]*\r?$")
ONLY_PLANS = re.compile(r"skywrights/plans/[\w./-]+\.md$")
SMALL = 3  # a change of up to this many files needs no plan
# What an agent reads as orders, in every folder, and what runs or steers this check, at the top.
ORDERS = set("agents.md agents.override.md claude.md claude.local.md .mcp.json .claude .codex .agents".split())
OURS = (".github/", "skywrights/")


@dataclass
class Answer:
    needs: list = field(default_factory=list)  # only the person can settle these
    fix: list = field(default_factory=list)  # the change has to change
    ask: list = field(default_factory=list)  # the reviewer has to answer these
    notes: list = field(default_factory=list)
    plan: str = ""  # where the plan is
    plan_text: str = ""
    free: bool = False  # only a plan, or a clean undo: no reviewer needed

    @property
    def word(self):
        return NEEDS if self.needs else FIX if self.fix else PASS


def planned(text):
    """{file or folder: what the plan says about it} from the bullets under `Files`."""
    found, inside = {}, False
    for line in re.sub(r"(?ms)^```.*?^```", "", text or "").splitlines():
        if re.match(r"#+[ \t]|(\d+\.[ \t]*)?\*\*", line):
            inside = bool(re.match(r"(?i)[#\d.*\s]*files\b", line))
        elif inside and (bullet := re.match(r"[ \t]*[-*][ \t]+(?:`([^`]+)`|([^\s:,]+))(.*)", line)):
            found[(bullet[1] or bullet[2]).strip().removeprefix("./")] = bullet[3]
    return found


def matches(path, patterns):
    """`folder/` is everything under it. Anything else is one path or a pattern with *."""
    return any(path.startswith(p) if p.endswith("/") else fnmatch.fnmatchcase(path, p) for p in patterns)


def is_undo(repo, base, commit, tree):
    """Does this change take back exactly one earlier commit, and do nothing else?"""
    messages = repo.git("log", "--format=%B", f"{base}..{commit}")
    undone = set(re.findall(r"(?m)^This reverts commit ([0-9a-f]{40})", messages))
    if len(undone) != 1:
        return False
    sha = undone.pop()
    if repo.run("merge-base", "--is-ancestor", sha, base).returncode:
        return False
    done = repo.run("merge-tree", "--write-tree", "--merge-base=" + sha, base, sha + "^1")
    return done.returncode == 0 and done.stdout.split()[0] == tree


def used(repo, main, plan):
    """Was this plan already used by something merged after the plan last changed?"""
    since = repo.git("log", "-1", "--first-parent", "-m", "--format=%H", main, "--", plan).strip()
    return plan in PLAN.findall(repo.git("log", "--format=%B", f"{since}..{main}"))


def look(repo, main, commit, tree=None):
    """The answer about one change. main gives the rules, commit is the newest commit of the change, and tree is
    its files when they aren't committed yet."""
    base = repo.git("merge-base", main, commit).strip()
    tree = tree or repo.git("rev-parse", commit + "^{tree}").strip()
    changes = repo.changes(base, tree)
    paths = [path for _, path in changes]
    if not paths:
        return Answer(fix=["nothing changed compared with the main branch"])
    if all(ONLY_PLANS.match(path) for path in paths):
        return Answer(free=True, notes=["this is only a plan. Merging it is the yes, and only the person merges it"])
    if is_undo(repo, base, commit, tree):
        return Answer(free=True, notes=["this takes back one earlier change and does nothing else"])
    text = repo.show(main, COMMANDS)
    if text is None:
        return Answer(needs=[f"{COMMANDS} isn't in the main branch yet. Merge what `skywrights init` wrote"])

    answer, commands = Answer(), settings(text)
    plans = sorted(set(PLAN.findall(repo.git("log", "--format=%B", base + ".." + commit))))
    files = {}
    if len(plans) > 1:
        answer.fix.append(f"the commits name {len(plans)} plans. One plan for each pull request")
    elif plans:
        answer.plan, plan_text = plans[0], repo.show(main, plans[0])
        if plan_text is None:
            answer.needs.append(f"the plan {plans[0]} isn't in the main branch yet, so it has no yes")
        else:
            answer.plan_text, files = plan_text, planned(plan_text)
            if used(repo, main, plans[0]):
                answer.needs.append(f"the plan {plans[0]} was already used by a merged change")
            if not files:
                answer.needs.append(f"the plan {plans[0]} has no list of files")
        if files:
            answer.needs += ["not in the plan: " + path for path in paths if not matches(path, files)]
    elif len(paths) > SMALL:
        answer.needs.append(f"{len(paths)} files changed and no commit names a plan. Up to {SMALL} can go without one")

    protected = names(commands.get("Protected"))
    # A whole folder in the plan doesn't approve the protected files in it, unless the folder itself is protected.
    approved = {f for f in files if not (f.endswith("/") or "*" in f) or _guarded(f, protected)}
    named = {path for path in paths if matches(path, approved)}
    for kind, path in changes:
        if path.startswith("skywrights/plans/"):
            answer.needs.append(f"a plan changes together with other files: {path}. Put it in its own pull request")
        elif path not in named and _guarded(path, protected):
            answer.needs.append("protected, and the plan doesn't name it: " + path)
        elif path not in named and (why := weaken.steers_tests(repo, base, tree, kind, path, text)):
            answer.needs.append(f"{why}, and the plan doesn't name it: {path}")
        if kind == "M" and weaken.is_test(path):
            answer.ask.append(f"An old test was changed: {path}. Is it still as strict, or does the plan ask for this?")
    # A plan can permit one of these for one file: "- `tests/test_mac.py`: allow skip, it needs a Mac"
    allowed = {
        (path, word) for path, says in files.items() for word in weaken.WORDS if re.search(rf"allow\b.*\b{word}", says)
    }
    fix, ask = weaken.lines(repo.diff(base, tree, "--unified=0", "--text"), allowed)
    answer.fix += fix
    answer.ask += ask
    return answer


def _guarded(path, protected):
    parts = path.lower().split("/")
    return bool(ORDERS.intersection(parts)) or path.lower().startswith(OURS) or matches(path, protected)
