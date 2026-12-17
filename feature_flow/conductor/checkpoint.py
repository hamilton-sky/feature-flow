"""The checkpoint of a checkpointed gate (`Gate: batch N` or `Gate: end` in commands.md).

Each ticket gets only the cheap checks (Quick, the floor guard, the footprint, test first) and its review is
deferred. Every N deferred tickets, and once more when no ticket is left, the checkpoint runs the full gate at HEAD
and each deferred ticket's Done when checks, then one reviewer reads the combined diff (the feature review, Final).
A failure is put on one ticket: a Done when check names its own ticket, and a red gate is traced to the first
ticket at whose last commit the gate fails. Only that ticket is reopened, with the report, and built again on top
of HEAD; the others stay deferred for the next checkpoint.
"""

import re

from feature_flow.verify import proof
from feature_flow.conductor.revisions import changed_files
from feature_flow.plan import tickets
from feature_flow.infra import git
from feature_flow.conductor import buildchecks, depth, gateskip, stories
from feature_flow.conductor.errors import Stop
from feature_flow.conductor.store import NOTE_SEP

PASSED, REOPENED = "passed", "reopened"


def lane_gate(ws, base, phase):
    """Verify the combined revision. A full checkpoint is guaranteed only for deferred tickets."""
    if not ws.gate_on:
        return None, ""
    if ws.checkpointing() and ws.deferred():
        if not ws.has_quick():
            return None, ""
        quick = True
    else:
        quick = ws.gate_quick()
    head = git.head(cwd=ws.folder)
    changed = changed_files(ws, base, head)
    key = gateskip.candidate(ws, changed)
    result = buildchecks.run_gate(ws, quick, changed, base=base)
    if git.head(cwd=ws.folder) != head or not git.is_clean(cwd=ws.folder):
        raise Stop("the %s gate changed the checkout at %s. Inspect %s before retrying" %
                   (phase.lower(), head, ws.folder))
    buildchecks.record_gate(ws, result if result.ok and gateskip.record(ws, key, changed) else None, quick, head)
    ws.log("%s-GATE-%s-%s" % (phase, "QUICK" if quick else "FULL", "PASS" if result.ok else "FAIL"))
    if result.ok:
        return None, ""
    problem = "the gate on its merge failed" if phase == "MERGE" else "the gate failed on top of the feature branch"
    return problem, result.out


def verify_lane_head(c):
    """Check a resumed or advanced branch even when every ticket had its own review."""
    if not c.gate_on or not c.num("done") or c.deferred():
        return
    head = git.head()
    if c.get("gate_at") in ("full " + head, "build " + head) and git.is_clean() and gateskip.current(c):
        return
    source, report, _ = buildchecks.Gate(quick=False).run(c)
    if source:
        raise Stop("the full gate failed on merged revision %s: %s" % (head, " ".join(report.split())[-500:]))
    if git.head() != head or not git.is_clean():
        raise Stop("the final gate changed the checkout at %s. Inspect the changes before retrying" % head)
    c.save()


def due(c, at_end=False):
    """True when a checkpoint runs now: a checkpointed gate, deferred tickets, and either every ticket is resolved
    (at_end), or N tickets are deferred and the feature review's last fix ticket (if one is open) is among them."""
    if not c.checkpointing() or not c.deferred():
        return False
    if c.all.get("checkpoint_sha") == git.head() and not stories.due_story(c):
        return False  # gated at this commit already: its review is next, or it passed
    if at_end:
        return True
    if stories.active(c):  # a story's end, not every N tickets
        return stories.due_story(c) is not None
    if c.settings.gate_every < 2 or len(c.deferred()) < c.settings.gate_every:
        return False
    waiting = c.all.get("checkpoint_wait", "")
    return not waiting or waiting in [num for num, _ in c.deferred()]


def ticket_path(c, num):
    folder = tickets.ticket_folder(c.plan)
    for path in tickets.ticket_files(str(folder)):
        if tickets.number(path) == num:
            return path
    return None


def resolved_at(sha, rel):
    """True when the ticket file rel says it is resolved (or done) at commit sha; False when it is not there."""
    try:
        text = git.show_text("%s:%s" % (sha, rel))
    except RuntimeError:
        return False
    return bool(re.search(r"^Status:[ \t]*(%s)\b" % "|".join(tickets.DONE), "\n".join(text.splitlines()[:20]),
                          re.MULTILINE | re.IGNORECASE))


def ticket_ends(c, items, base):
    """[(num, base, path, end)] for the deferred items, in the order they were built: end is the first commit on
    the first-parent line base..HEAD at which the ticket is resolved (its own commit, or its lane's merge), or None."""
    commits = git._git("rev-list", "--first-parent", "--reverse", "%s..HEAD" % base).stdout.split()
    out = []
    for num, start in items:
        path = ticket_path(c, num)
        end = None
        if path is not None and commits:
            rel = proof.repo_relative(path)
            # the file only changes at the commits that touch it (against their first parent), so only the first
            # commit and those can be the first resolved one: one git log a ticket, not one git show a commit
            touched = set(git._git("log", "--first-parent", "--format=%H", "%s..HEAD" % base, "--", ":(top,literal)" + rel,
                                   check=False).stdout.split())
            for sha in [sha for sha in commits if sha == commits[0] or sha in touched]:
                if resolved_at(sha, rel):
                    end = sha
                    break
        out.append((num, start, path, end))
    order = {sha: i for i, sha in enumerate(commits)}
    return sorted(out, key=lambda item: order.get(item[3], len(commits)))


def gate_at(c, sha, base):
    """The full gate's (source, report) with HEAD detached at sha; (None, "") when it passes."""
    git._git("checkout", "-q", "--detach", sha)
    c.st["base"] = base
    source, report, _ = buildchecks.Gate(quick=False).run(c)
    return source, report


FAILED_LINE = re.compile(r"^gate: (?:Check [^:]+|\w+) (?:failed|timed out)|^\s*(?:FAIL|ERROR|FAILED)\b[: ]")


def failure(report):
    """What a red gate's report says failed, as a set of lines: the gate command that failed and the FAIL, ERROR
    or FAILED lines of its output, ignoring timings and line numbers but preserving test identifiers."""
    found = set()
    for line in (report or "").splitlines():
        if FAILED_LINE.match(line):
            stable = re.sub(r"\b\d+(?:\.\d+)?(?=\s*(?:ms|s|seconds?)\b)", "#", line.strip())
            found.add(re.sub(r"(?<=line )\d+\b|(?<=:)\d+\b(?!:)", "#", stable))
    return found


def same_failure(one, other):
    """True when two red reports name the same failure: the same failing command and, when both list failing
    tests, at least one in common."""
    a, b = failure(one), failure(other)
    gate_a = {line for line in a if line.startswith("gate: ")}
    gate_b = {line for line in b if line.startswith("gate: ")}
    if gate_a != gate_b:
        return False
    tests_a, tests_b = a - gate_a, b - gate_b
    return not (tests_a and tests_b) or bool(tests_a & tests_b)


def blame_gate(c, ends, base, home, head_report=""):
    """(the deferred ticket that broke the gate, sure) when the gate fails at HEAD with head_report. A search
    by halving finds a ticket at whose end the gate fails while it passed at the ticket before (or at base); then
    the failure there is compared with the one at HEAD. When they differ (the gate went red, green and red again:
    a different failure later), the tickets are walked back from the last one while the failure is HEAD's, and
    the first of that run is blamed. sure is False when that still does not pin it down. None: no ticket built."""
    built = [item for item in ends if item[3]]
    if not built:
        return None
    c.st["batch_restore"] = home
    c.save()
    seen = {}

    def red(i):  # the gate's report at the end of built[i], "" when it passes (each end gated once)
        if i not in seen:
            source, report = gate_at(c, built[i][3], base)
            seen[i] = (report or "red") if source else ""
        return seen[i]

    lo, hi = 0, len(built) - 1  # the gate fails at HEAD, so assume it fails at the last end too
    try:
        while lo < hi:
            mid = (lo + hi) // 2
            if red(mid):
                hi = mid
            else:
                lo = mid + 1
        sure = bool(red(lo)) and same_failure(red(lo), head_report)
        if not sure and red(len(built) - 1) and same_failure(red(len(built) - 1), head_report):
            first = len(built) - 1  # walk back over the run of HEAD's own failure
            while first > 0 and red(first - 1) and same_failure(red(first - 1), head_report):
                first -= 1
            lo, sure = first, first == 0 or not red(first - 1)
        elif not red(lo):
            lo = len(built) - 1  # it fails at HEAD only: the last ticket, unsure
    finally:
        git._git("checkout", "-q", home)
        c.st["batch_restore"] = ""
        c.save()
    c.log("CHECKPOINT-BLAME %s %d gate run(s)%s" % (built[lo][0], len(seen), "" if sure else " UNSURE"))
    return built[lo], sure


def reopen(c, item, source, report):
    """Reopen the ticket of item with what failed, take it out of the deferred list, commit."""
    num, _, path, _ = item
    round_no = c.num_all("checkpoint_round") + 1
    if round_no > c.max_rounds:
        raise Stop("the checkpoint of %s still fails after %d round(s): %s. the user decides what happens next"
                   % (c.feature, c.max_rounds, source))
    tickets.append_findings(path, round_no, "checkpoint, %s" % source, report)
    tickets.set_open(path)
    later = stories.reopen_after(c, path, source)
    if not git.commit_paths([path] + later, "chore(%s): %s back to open from the checkpoint" % (c.feature, num)):
        raise Stop("cannot commit %s. this session must be allowed to run git commit" % path)
    nums = {num} | {tickets.number(p) for p in later}
    c.all["deferred"] = " ".join(i for i in c.all.get("deferred", "").split() if i.split(":")[0] not in nums)
    if not (stories.active(c) and stories.of(c, path)):  # a story ticket stays in its story's build
        c.all["no_batch"] = " ".join(c.all.get("no_batch", "").split() + [num])  # in fast mode: built alone
    c.all.update({"checkpoint_round": round_no, "phase": ""})
    c.save()
    c.all["num"] = num
    c.log("CHECKPOINT-FAIL")


def run(c, only=None):
    """The checkpoint at HEAD: PASSED (the feature review of the deferred tickets is next) or REOPENED (one ticket
    is open again and the run goes on with it). only: the ticket numbers to check and blame (the deferred tickets
    of a story); by default a due story's with stories, else every deferred ticket."""
    from feature_flow.conductor.phases.final import Final  # final imports the phases, which import this
    if not git.is_clean():
        raise Stop("working tree is not clean at the checkpoint of %s, commit or stash first" % c.feature)
    home = git._git("symbolic-ref", "-q", "--short", "HEAD", check=False).stdout.strip()
    if not home:
        raise Stop("HEAD is detached at the checkpoint of %s. a builder must not switch branches" % c.feature)
    story = stories.due_story(c) if only is None and stories.active(c) else None
    if story:
        only = [tickets.number(p) for p in stories.members(c, story.name)]
    items = [item for item in c.deferred() if only is None or item[0] in only]
    base = stories.oldest_base(items) if only else Final.feature_base(c)
    c.all.update({"num": "all", "ticket": "", "due_checks": ""})
    c.log("CHECKPOINT %d" % len(items))
    c.st["base"] = base
    source, report, _ = buildchecks.Gate(quick=False).run(c)
    ends = ticket_ends(c, items, base)
    if source:
        found = blame_gate(c, ends, base, home, report)
        if found is None:
            raise Stop("the full gate fails at the checkpoint of %s, and no deferred ticket's commit was found to "
                       "blame: %s" % (c.feature, (report.strip().splitlines() or [""])[-1]))
        culprit, sure = found
        depth.retighten_ticket(c, culprit[2], "full run")
        if sure:
            why = ("the full gate failed at the checkpoint. it passed before this ticket and fails after it with the "
                   "failure below, so this ticket most likely broke it. fix it on top of the code as it is now.")
        else:
            why = ("the full gate failed at the checkpoint, and the conductor could not pin the failure below on one "
                   "ticket (it changed between tickets, or appears only at HEAD). this ticket is the best guess: "
                   "check first whether the failure comes from this ticket's change at all, and say so in your "
                   "Answer if it does not. fix it on top of the code as it is now.")
        reopen(c, culprit, source, why + "\n\n" + report)
        return REOPENED
    acceptance_notes = []
    for item in ends:
        num, start, path, _ = item
        if path is None:
            continue
        c.st.update({"ticket": path, "num": num, "base": start, "due_checks": ""})
        failed, report, _ = buildchecks.DoneWhen().run(c)
        if failed:
            depth.retighten_ticket(c, path, "full run")
            reopen(c, item, failed, "its Done when checks failed at the checkpoint, with every ticket since the "
                   "last one built.\n\n" + report)
            return REOPENED
        failed, report, notes = buildchecks.TicketAcceptance().run(c)
        if failed:
            depth.retighten_ticket(c, path, "full run")
            reopen(c, item, failed, "the acceptance tests its `Acceptance:` line maps to it fail at the checkpoint, "
                   "with every ticket since the last one built.\n\n" + report)
            return REOPENED
        acceptance_notes.extend("Ticket %s: %s" % (num, note) for note in notes)
        c.write_due("%s (left for later)" % tickets.name(path))
    if acceptance_notes:
        c.all["checkpoint_acceptance"] = NOTE_SEP.join(acceptance_notes)
    else:
        c.all.pop("checkpoint_acceptance", None)
    c.all.update({"num": "all", "ticket": "", "base": base, "checkpoint_sha": git.head(), "checkpoint_wait": ""})
    c.all["checkpoint_story"] = story.name if story else ""
    c.save()
    c.log("CHECKPOINT-PASS")
    return PASSED
