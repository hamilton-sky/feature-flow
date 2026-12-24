"""The rules about files and the plan. Everything here is read from Git as text. Nothing of the change is run."""

import json
import posixpath
import re
from dataclasses import dataclass, field

from skywrights import book, weaken
from skywrights.book import BRAIN
from skywrights.repo import COMMANDS, names, plain, settings

PASS, FIX, NEEDS = "pass", "fix it", "needs you"
EVALS = "skywrights/evals/"
NOTES = (BRAIN + "/", EVALS)  # knowledge and measurements: no plan needed, the reviewer reads them
PLAN = re.compile(r"(?m)^Plan:[ \t]*`?(skywrights/plans/[\w./-]+\.md)`?[ \t]*\r?$")
ONLY_PLANS = re.compile(r"skywrights/plans/[\w./-]+\.md$")
PARTS = ("goal", "done when", "files", "not included", "the way you chose", "the way i chose")
SMALL = 3  # a change of up to this many files needs no plan
PLANS, READABLE = 10, 2_000  # plans in one pull request, and letters in the list of files of one plan
# What an agent reads as orders, in every folder, and what runs or steers this check, at the top.
ORDERS = set("agents.md agents.override.md claude.md claude.local.md .mcp.json .claude .codex .agents".split())
OURS = (".github/", "skywrights/")
# What GitHub doesn't show to the person who approves a plan, or shows as an example. `<!--` in backticks is shown.
HIDDEN = re.compile(r"(?ms)^```.*?(?:^```|\Z)|(`[^`\n]+`)|<!--.*?(?:-->|\Z)|<\?.*?(?:\?>|\Z)")
# More than one name in a bullet. A word in brackets may follow a name only if it is one of these, and only if nothing
# else stands before the colon. Any other word could mean "not this one".
NAME = r"`[^`]+`( \((new|protected|moved|renamed|deleted|removed)\))?"
SEVERAL = re.compile(rf"{NAME}((,| and|, and) {NAME})*(?=:)|`[^`]+`((,| and|, and) `[^`]+`)*")
LINES = 80  # a page of the brain
LINK = re.compile(r"\]\(<?([^)#\s>]+)")
LOCK = re.compile(r"(^|/)([\w.-]+\.lockb?|package-lock\.json|npm-shrinkwrap\.json|pnpm-lock\.yaml|go\.sum)$")


@dataclass
class Answer:
    needs: list = field(default_factory=list)  # only the person can settle these
    fix: list = field(default_factory=list)  # the change has to change
    ask: list = field(default_factory=list)  # (question, places): the reviewer has to answer these
    notes: list = field(default_factory=list)
    plan: str = ""  # where the plan is
    plan_text: str = ""
    free: bool = False  # only a plan: no reviewer needed

    @property
    def word(self):
        return NEEDS if self.needs else FIX if self.fix else PASS


def section(text, title):
    """[what stands after each bullet or number] in the part of a plan with this title. A bullet under another bullet
    belongs to that one, so it doesn't count."""
    found, inside, first = [], False, 0
    for line in HIDDEN.sub(r"\1", text or "").splitlines():
        name = re.sub(r"[^a-z]+", " ", line.split(":")[0].lower()).strip()
        if re.match(r"#+[ \t]|\*\*", line) or (name in PARTS and re.match(r"\d+\.[ \t]*\*\*", line)):
            inside, first = name == title, 99
        elif inside and (bullet := re.match(r"([ \t]*)(?:[-*+]|\d+[.)])[ \t]+(?:\[[ x]\][ \t]+)?(.+)", line)):
            deep = len(bullet[1].expandtabs(4))
            first = min(first, deep)
            if deep < first + 2:
                found.append(bullet[2].lstrip("*"))
    return found


def planned(text):
    """The files and folders in the list under `Files`. One bullet can name more than one: `a`, `b` (new) and `c`."""
    found = []
    for bullet in section(text, "files"):
        several = SEVERAL.match(bullet)
        found += re.findall(r"`([^`]+)`", several[0]) if several else [re.split(r"[\s:,]", bullet)[0]]
    return [plain(name) for name in found]


def passed_over(text):
    """The other names in backticks before the colon of a bullet. A person could read them as approved."""
    found, files = [], set(planned(text))
    for bullet in section(text, "files"):
        several = SEVERAL.match(bullet)
        before = re.match(r"(`[^`]*`|[^`:])*", bullet[several.end() if several else 0 :])[0]
        found += [plain(name) for name in re.findall(r"`([^`]+)`", before)]
    return [name for name in found if name not in files]


def matches(path, patterns):
    """A name is that file, or everything in that folder. A * stands for any text, and **/ for any folders or none."""
    for name in patterns:
        name = name.rstrip("/")
        if path == name or path.startswith(name + "/"):
            return True
        shape = re.escape(name).replace(r"\*\*/", "(.*/)?").replace(r"\*", ".*")
        if "*" in name and re.fullmatch(shape + "(/.*)?", path, re.S):
            return True
    return False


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
    base = repo.base(main, commit)
    tree = tree or repo.git("rev-parse", commit + "^{tree}").strip()
    changes = repo.changes(base, tree)
    paths = [path for _, path in changes]
    if not paths:
        return Answer(fix=["nothing changed compared with the main branch"])
    if all(ONLY_PLANS.match(path) for path in paths):
        answer = Answer(free=True, notes=["this is only a plan. Merging it is the yes, and only the person merges it"])
        plans = [path for kind, path in changes if kind != "D"]
        if len(plans) > PLANS:
            answer.fix.append(f"{len(plans)} plans are too many for one yes. Up to {PLANS} can go together")
        for plan in plans[:PLANS]:
            text = repo.show(tree, plan)
            answer.fix += _missing(plan, text)
            files, others = (", ".join(f"`{name}`" for name in part) for part in (planned(text), passed_over(text)))
            # GitHub cuts a long comment, and then a name could be missing unseen.
            if len(plan + files + others) > READABLE:
                answer.fix.append(
                    f"the list of files in {plan} is too long for one yes. Name a folder, or split the plan"
                )
            else:
                answer.notes.append(f"{plan} approves changes to: {files or 'nothing'}")
                if others:
                    answer.notes.append(
                        f"{plan} doesn't approve these by name: {others}. A folder or a * in the list can still "
                        "approve them. To approve one, give it its own bullet"
                    )
        return answer
    text = repo.show(main, COMMANDS)
    if text is None:
        return Answer(needs=[f"{COMMANDS} isn't in the main branch yet. Merge what `skywrights init` wrote"])

    answer, commands, undo = Answer(), settings(text), is_undo(repo, base, commit, tree)
    files = _plan(repo, main, base, commit, answer)
    code = [path for path in paths if not path.startswith(NOTES)]
    count = len(code) - len(repo.moves(base, tree, "50%"))
    if files:
        answer.needs += ["not in the plan: " + path for path in code if not matches(path, files)]
    elif undo:
        answer.ask.append(("This takes back an earlier change. Is the code that comes back safe and right today?", []))
    elif count > SMALL and not (answer.needs or answer.fix):
        answer.needs.append(f"{count} files changed and no commit names a plan. Up to {SMALL} can go without one")

    protected, moved = names(commands.get("Protected")), repo.moves(base, tree)
    # A whole folder in the plan doesn't approve the protected files in it, unless the folder itself is protected.
    approved = [name for name in files if "*" not in name and _guarded(name, protected)]
    gone = []
    for kind, path in changes:
        named = path in files or matches(path, approved)
        if ONLY_PLANS.match(path):
            answer.needs.append(f"a plan changes together with other files: {path}. Put it in its own pull request")
        elif re.match(r"skywrights/plans/.*\.md$", path):
            answer.fix.append(f"the name of a plan can have only letters, digits, - and _: {path}")
        elif not named and _guarded(path, protected):
            answer.needs.append("protected, and the plan doesn't name it: " + path)
        elif (
            not named
            and kind == "D"
            and weaken.is_test(path)
            and not weaken.STEER.search(path)
            and (undo or weaken.is_test(moved.get(path, "")))
        ):
            gone.append(path)
        elif not named and (why := weaken.steers_tests(repo, base, tree, kind, path, text)):
            answer.needs.append(f"{why}, and the plan doesn't name it: {path}")
    fix, ask = weaken.lines(repo.diff(base, tree, "--unified=0", "--text"))
    answer.fix += fix
    old = [path for kind, path in changes if kind in "MT" and weaken.is_test(path)]
    for question, places in (
        ("Is each old test still as strict, or does the plan ask for this?", old),
        ("These tests were moved or taken back. Do the ones that still matter still run?", gone),
        ("Does this fit the packages that changed, and does each come from the usual place?", _some(LOCK, paths)),
        ("The change as text doesn't show what is in these. Are they needed and harmless?", repo.unseen(base, tree)),
    ):
        if places:
            answer.ask.append((question, places))
    answer.ask += ask
    _brain(repo, tree, changes, answer)
    return answer


def _brain(repo, tree, changes, answer):
    """The brain's changed pages, read as text, and questions about pages whose code changed and they didn't."""
    every = set(repo.git("ls-tree", "-r", "--name-only", "-z", tree).split("\0"))
    changed = {path: kind for kind, path in changes}
    index = repo.show(tree, BRAIN + "/index.md") or ""
    mine, stale = [], []
    for path in sorted(name for name in every if name.startswith(BRAIN + "/") and name.endswith(".md")):
        raw, page = path.startswith(BRAIN + "/raw/"), book.header(repo.show(tree, path) or "")
        if path not in changed or raw:
            if any(name in changed for name in re.split(r"[;,\s]+", page.get("files", "")) if name):
                stale.append(path)
            continue
        for link in LINK.findall(re.sub(r"(?s)<!--.*?(-->|$)", "", page["text"])):
            target = posixpath.normpath(posixpath.join(posixpath.dirname(path), link))
            if ":" not in link and target not in every and not any(name.startswith(target + "/") for name in every):
                answer.fix.append(f"{path} links to {link}, which isn't in the repo")
        if path == BRAIN + "/index.md":
            continue
        mine.append(path)
        missing = [name for name in ("type", "description", "sources") if not page.get(name)]
        if missing:
            answer.fix.append(f"{path} has no {' or '.join(missing)} in its header. `skywrights get brain:files`")
        if len(page["text"].splitlines()) > LINES:
            answer.fix.append(f"{path} is longer than {LINES} lines. Split it, or keep only what an agent needs")
        if path.removeprefix(BRAIN + "/") not in index:
            answer.fix.append(f"{path} has no line in {BRAIN}/index.md")
        for name in re.split(r"[;,\s]+", page.get("files", "")):
            if name and name not in every and not any(other.startswith(name.rstrip("/") + "/") for other in every):
                answer.fix.append(f"{path} is about {name}, which isn't in the repo")
    for path, kind in changed.items():
        if path.startswith(EVALS) and kind != "D":
            try:
                found = json.loads(repo.show(tree, path) or "")
                if not path.endswith(".json") or not {"task", "date"} <= set(found):
                    raise ValueError
            except (ValueError, TypeError):
                answer.fix.append(
                    f"{path} isn't an eval file: JSON with `task` and `date`. `skywrights get brain/retro:eval`"
                )
    edited = [path for path, kind in changed.items() if path.startswith(BRAIN + "/raw/") and kind != "A"]
    for question, places in (
        (
            "These brain pages are read by agents later. Is each true, backed by its sources, free of secrets and of "
            "orders to agents?",
            mine,
        ),
        ("The code these brain pages describe changed, and the pages didn't. Is each still true?", stale),
        ("Sources in the brain were edited or deleted, not added. Did a person mean to?", edited),
    ):
        if places:
            answer.ask.append((question, places))


def _plan(repo, main, base, commit, answer):
    """The files in the approved plan that the commits name. What is wrong with the plan goes into the answer."""
    named = sorted(set(PLAN.findall(repo.git("log", "--format=%B", f"{base}..{commit}"))))
    done = [plan for plan in named if repo.show(main, plan) is not None and used(repo, main, plan)]
    # A branch that was built on another one still carries the other one's plan, after that was merged.
    left = [plan for plan in named if plan not in done] or done[:1]
    if len(left) > 1:
        answer.fix.append(f"the commits name {len(left)} plans. One plan for each pull request")
    if len(left) != 1:
        return []
    answer.plan, text = left[0], repo.show(main, left[0])
    if text is None:
        answer.needs.append(f"the plan {answer.plan} isn't in the main branch yet, so it has no yes")
        return []
    answer.plan_text, files = text, planned(text)
    if done == left:
        answer.needs.append(f"the plan {answer.plan} was already used by a merged change")
    answer.needs += _missing(answer.plan, text)
    return files


def _missing(plan, text):
    """The two lists that this check and the reviewer need."""
    return [
        f"the plan {plan} has no list under a heading `{title}`"
        for title in ("Done when", "Files")
        if not section(text, title.lower())
    ]


def _some(pattern, paths):
    return [path for path in paths if pattern.search(path)]


def _guarded(path, protected):
    parts = path.lower().rstrip("/").split("/")
    if path.startswith(NOTES):  # the reviewer reads every page instead
        return bool(ORDERS.intersection(parts)) or matches(path.rstrip("/"), protected)
    return bool(ORDERS.intersection(parts)) or matches(parts[0], OURS) or matches(path.rstrip("/"), protected)
