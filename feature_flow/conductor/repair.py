"""Repair mode: a plan repair measured against the plan it started from (its baseline: the plan folder at repair_sha,
whose tree replan-prompt recorded as repair_plan), the `repair-check` command, and consults on the existing plan while a
repair is pending. The comparison itself is feature_flow/plan/repaircheck.py."""


from feature_flow.verify import proof
from feature_flow.plan import repaircheck, tickets
from feature_flow.infra import git
from feature_flow.conductor import block_repair, block_runtime
from feature_flow.conductor.errors import Stop
from feature_flow.conductor.planning import Planner


SUSPENDED = "repair_suspended"  # NN:base:tip of work parked while dependencies are built
PARKING = "repair_parking"  # parent:target of a prepared forward change to the branch
REPLAYING = "repair_replaying"  # parent:target, and the regular per-ticket state saved at parent
CONFLICT = "repair_conflict"  # NN:base for a manual replay after a conflict


def plan_rel(c):
    """The plan folder relative to the top of the repo, POSIX."""
    return proof.repo_relative(c.plan).rstrip("/")


def repair_problems(c, extra=()):
    """(the report lines, clean) of the pending repair against the plan it started from (the repair's baseline:
    the plan at repair_sha, whose tree replan-prompt recorded). Stops when the baseline cannot be told."""
    sha, tree = c.all.get("repair_sha"), c.all.get("repair_plan")
    if not sha:
        raise Stop("no plan repair is pending for %s. run replan-prompt repair first" % c.feature)
    now = repaircheck.plan_tree(sha, plan_rel(c))
    if not tree or now != tree:
        raise Stop("cannot tell the repair's baseline: the plan at %s is %s, and the repair recorded %s. run "
                   "replan-prompt repair again to start the repair from the plan as it is"
                   % (sha[:12], (now or "missing")[:12], (tree or "nothing")[:12]))
    try:
        found = repaircheck.compare(plan_rel(c), sha, cwd=str(c.top))
    except repaircheck.BaselineError as err:
        raise Stop("cannot read the repair's baseline: %s" % err)
    return found, repaircheck.lines(found, sha, tree, extra)


def repair_check(c):
    """`repair-check`: the repaired plan against its baseline, before the session shows it to the user and commits
    it: the footprint each ticket gains or loses, the problems the plan already had (shown, never blocking) and the
    ones the repair adds (blocking), and whether a resolved ticket changed.
    For Block Flow, save the digest of the exact draft presented for approval."""
    c.check_owner()
    from feature_flow.conductor import guards  # the guards import this module

    guards.require_plan_repair(c)
    data = block_runtime.active(c)
    if data is not None:
        return block_repair.repair_check(c, data)
    resolved = resolved_changed(c, c.all["repair_sha"], worktree=True)
    extra = ["resolved ticket changed: %s (put it back: git checkout %s -- %s)"
             % (resolved, c.all["repair_sha"][:12], resolved)] if resolved else []
    found, (report, clean) = repair_problems(c, extra)
    c.log("REPAIR-CHECK-%s" % ("OK" if clean else "BLOCKED"))
    head = "OK repair check of %s" % c.feature if clean else "BLOCKED repair check of %s" % c.feature
    return "\n".join([head] + report)


def ticket_changes(c, sha, worktree=False):
    """Whole repository paths for the configured ticket folder, including both sides of moves."""
    folder = tickets.ticket_folder(c.plan).as_posix()
    args = ("diff", "--name-only", "-z", "--no-relative", "--no-renames", sha)
    revisions = () if worktree else ("HEAD",)
    return git._git(*args, *revisions, "--", ":(literal)" + folder).stdout.split("\0")[:-1]


def resolved_changed(c, sha, worktree=False, *, changes=None):
    """The first ticket file that was resolved at sha and differs now (in HEAD, or with worktree the working tree),
    or None."""
    if changes is None:
        changes = ticket_changes(c, sha, worktree)
    for path in changes:
        try:
            before = git.show_text("%s:%s" % (sha, path))
        except RuntimeError:
            continue  # a new ticket
        if tickets.status_of_text(before) in tickets.DONE:
            return path
    return None


def committed(c):
    """After the repaired plan is committed: stop while it adds problems the baseline did not have (repair_sha stays,
    so the next `next` checks again), else log each ticket's footprint move and how many problems it inherited."""
    sha = c.all["repair_sha"]
    found, (report, clean) = repair_problems(c)
    if not clean:
        c.log("REPAIR-BLOCKED")
        raise Stop("the plan repair adds problems the plan did not have: %s. fix them in a new commit (the "
                   "inherited ones stay as they are); `python3 scripts/flow-status.py %s --lint --baseline %s` "
                   "lists both" % ("; ".join(found["new"][0] + found["new"][1])[:600], c.feature, sha[:12]))
    for line in found["footprint"]:
        c.log("REPAIR-FOOTPRINT " + " ".join(line.split())[:200])
    kept = len(found["inherited"][0]) + len(found["inherited"][1])
    if kept:
        c.log("REPAIR-INHERITED %d" % kept)


def consult_prompt(c, role, question_file):
    """A consultant's prompt on the plan that exists, while a repair is pending; before that, what to run first."""
    c.check_owner()
    if not c.all.get("repair_sha"):
        raise Stop("%s exists, and a consult on an existing plan is for repairing it: run replan-prompt repair "
                   "first, then consult-prompt with the planner's question" % c.plan.as_posix())
    return Planner(c).consult_prompt(role, question_file, repair=c.ticket() if c.all.get("phase") else "")


def pending_ticket(c):
    """The stopped ticket in the repaired graph and the dependencies still blocking it."""
    num = c.all.get("repair_num")
    if not num or num != c.get("num") or c.all.get("phase") not in ("build", "ask"):
        return None, []
    graph = _graph(c)
    ticket = int(num)
    if ticket not in graph.seen:
        raise Stop("the plan repair removed the active ticket %s. restore it in the plan before running next" % num)
    return graph.path[ticket], [graph.lab.get(dep, str(dep)) for dep in graph.blockers(ticket)]


def _graph(c):
    folder = tickets.ticket_folder(c.plan)
    return tickets.Graph(tickets.ticket_files(folder.as_posix()))


def suspended(c):
    """The saved ranges by number, each pinned by the feature branch's own history."""
    saved = (item.split(":", 1) for item in c.all.get(SUSPENDED, "").split())
    return dict(saved)


def _set_suspended(c, entries):
    if entries:
        c.all[SUSPENDED] = " ".join("%s:%s" % item for item in sorted(entries.items()))
    else:
        c.all.pop(SUSPENDED, None)


def _finish_move(c, key):
    parent, target = c.all[key].split(":")
    head = git.head()
    if head not in (parent, target) or not git.is_clean():
        raise Stop("cannot finish the repair's branch update from %s to %s. return to that clean branch and "
                   "run next" % (parent[:12], target[:12]))
    if head != target:
        try:
            git._git("merge", "-q", "--ff-only", target)
        except RuntimeError as err:
            raise Stop("cannot finish the repair's branch update: %s" % err)
    del c.all[key]


def finish_parking(c):
    """Complete a pending branch move before letting the scheduler choose another ticket."""
    if c.all.get(PARKING):
        _finish_move(c, PARKING)
        c.save()


def park(c, path, blockers, tip):
    """Back out the active ticket's code by a forward commit, preserving its old work and the repaired plan."""
    before = c.get("base")
    head, plan = git.head(), plan_rel(c)
    if not git._git("symbolic-ref", "-q", "HEAD", check=False).stdout.strip():
        raise Stop("check out the feature branch before applying the prerequisite repair")
    if not before or not git.is_ancestor(tip, head) or _first_parent_commits(before, tip) is None:
        raise Stop("cannot preserve ticket %s's partial work because its start and repair baseline do not match "
                   "the current history" % c.get("num"))
    try:
        outside_plan = git.binary_diff(tip, head, plan, cwd=c.top)
        patch = git.binary_diff(tip, before, plan, cwd=c.top)
    except RuntimeError as err:
        raise Stop("cannot read the prerequisite repair's changes: %s" % err)
    if outside_plan:
        raise Stop("the repair committed changes outside its plan. return those paths to their value at %s in a "
                   "new commit before running next" % tip[:12])
    # Batch work before the first unresolved ticket has to be accounted for separately by the batch judge.
    check_batch(c)
    if tickets.status(path) != "open":
        tickets.set_open(path)
        if not git.commit_paths([path], "chore(%s): %s open again after the plan repair" % (c.feature, c.get("num"))):
            raise Stop("cannot commit %s reopened after the plan repair" % path)
        head = git.head()
    try:
        target = git.commit_patch(head, patch, "chore(%s): park partial work on %s" % (c.feature, c.get("num")),
                                  cwd=c.top)
    except RuntimeError as err:
        raise Stop("cannot park partial work on %s: %s" % (c.get("num"), err))
    num = c.get("num")
    if target != head:
        entries = suspended(c)
        entries[num] = "%s:%s" % (before, tip)
        _set_suspended(c, entries)
        c.all[PARKING] = "%s:%s" % (head, target)
    keep_alone(c, num)
    c.st["phase"] = ""
    c.all.pop("batch", None)
    c.log("REPAIR-BLOCKED-BY " + ",".join(blockers))


def check_batch(c):
    """Only the batch judge can assign completed batch members their individual ranges."""
    if c.get("batch") and any(tickets.status(path) != "open" for path in [c.ticket()] + c.get("batch").split()):
        raise Stop("this batch has ticket status changes. run next to judge the batch before repairing a ticket")


def _first_parent_commits(before, tip):
    if before == tip:
        return []
    result = git._git("rev-list", "--reverse", "--first-parent", "%s..%s" % (before, tip), check=False)
    commits = result.stdout.split()
    if result.returncode == 0 and commits and git.commit_sha(commits[0] + "^") == before:
        return commits
    return None


def prepare_replay(c):
    """Prepare a replay in a temporary index, after the scheduler has started the now-ready ticket."""
    num = c.get("num")
    saved = suspended(c).get(num)
    if not saved:
        return
    before, tip = saved.split(":")
    parent = target = c.get("base")
    plan = plan_rel(c)
    commits = _first_parent_commits(before, tip)
    if commits is None:
        raise Stop("cannot replay ticket %s: its saved base %s is no longer on its recorded first-parent history"
                   % (num, before[:12]))
    try:
        for commit in commits:
            patch = git.binary_diff(commit + "^", commit, plan, cwd=c.top)
            if patch:
                message = git._git("show", "-s", "--format=%B", commit).stdout
                target = git.commit_patch(target, patch, message, cwd=c.top)
    except RuntimeError as err:
        c.all[CONFLICT] = "%s:%s" % (num, parent)
        c.save()
        details = " ".join(str(err).split())
        raise Stop("cannot replay ticket %s's saved work from %s..%s onto %s: %s. apply the saved work outside "
                   "the plan with the conflicts resolved, commit it, then run `feature-flow resume %s %s --from %s`"
                   % (num, before[:12], tip[:12], parent[:12], details, c.feature, num, parent[:12]))
    c.all[REPLAYING] = "%s:%s" % (parent, target)
    c.save()


def finish_replay(c):
    """Finish a prepared replay, keeping the new base for the build and every check it uses."""
    if not c.all.get(REPLAYING):
        return False
    _finish_move(c, REPLAYING)
    forget_suspension(c, c.get("num"))
    c.log("REPAIR-RESTORED-WORK")
    return True


def forget_suspension(c, num):
    entries = suspended(c)
    entries.pop(num, None)
    _set_suspended(c, entries)
    if c.all.get(CONFLICT, "").startswith(num + ":"):
        c.all.pop(CONFLICT)


def keep_alone(c, num):
    alone = c.all.get("no_batch", "").split()
    if num not in alone:
        c.all["no_batch"] = " ".join(alone + [num])


def check_recovery(c):
    """Reset and resume must leave a pending prerequisite repair for next to accept."""
    if c.all.get(PARKING) or c.all.get(REPLAYING) or (
            c.all.get("repair_sha") and git.head() != c.all["repair_sha"] and pending_ticket(c)[1]):
        raise Stop("run next to finish applying the prerequisite repair before resetting or resuming")


def check_resume(c, num, chosen):
    """A parked range can be resumed manually only from the post-prerequisite replay base."""
    if num not in suspended(c):
        return False
    graph = _graph(c)
    if int(num) not in graph.seen or graph.blockers(int(num)):
        raise Stop("ticket %s is waiting for its repaired dependencies. run next to build the ready tickets" % num)
    conflict = c.all.get(CONFLICT, "")
    sha = git.commit_sha(chosen) if chosen else None
    if not sha or conflict != "%s:%s" % (num, sha) or sha == git.head():
        raise Stop("ticket %s has saved work from its plan repair. run next to restore it, or after a replay "
                   "conflict commit the resolved work and resume from the base shown in the conflict" % num)
    return True
