"""The run steps that end a session or repair the plan: the handoff and the plan repair.

`handoff` hands the session off once `after_tickets` tickets are done: "by-mode" is the mode's limit
(`c.per_session`), a number is the document's own limit, and `FLOW_TICKETS_PER_SESSION` still wins when set.
`plan_repair` runs under the stage its caller names in `ctx["stage"]`: "repair" marks that the document has the
step (a flow without it has no repair), "after_repair" accepts the committed repair and returns the line that
builds the ticket again. A step the stage does not name does nothing.
"""

from feature_flow.conductor import guards, repair
from feature_flow.conductor.handlers._result import Result
from feature_flow.infra import git
from feature_flow.plan import tickets
from feature_flow.conductor.errors import Stop


def handoff_override(settings, step):
    """An approved step can specify a limit unless the session supplied one explicitly."""
    after = step["inputs"].get("after_tickets")
    if isinstance(after, float) and after.is_integer():
        after = int(after)
    if type(after) is int and not settings.per_session_given:
        return after
    return None


def _handoff(c, step, ctx):
    if ctx.get("stage") != "handoff":
        return None
    after = handoff_override(c.settings, step)
    if after is not None:
        c.per_session = after
    limit, busy = c.per_session, ctx.get("busy", [])
    if limit > 0 and c.num("session_done") + len(busy) >= limit:
        return Result(c.emit("WAIT %s" % ",".join(map(str, busy))) if busy else c.handoff(), True)
    return None


def after_repair(c):
    """Accept the committed repair. A blocked ticket waits for the normal scheduler; a ready one starts again."""
    from feature_flow.conductor.phases.build import Build  # the phases import the guards
    repair.finish_parking(c)
    if repair.finish_replay(c):
        return Build.hand_out(c)
    sha, num = c.all.get("repair_sha"), c.all.get("repair_num")
    if not sha or git.head() == sha:
        return None
    if not git.is_clean():
        raise Stop("commit or stash outstanding work before applying the plan repair")
    started = c.get("base") if num and c.get("num") == num and c.all.get("phase") in ("build", "ask") else ""
    if c.all.get("repair_plan"):  # a repair started before 0.41.0 has no baseline: it is checked as before
        repair.committed(c)
    path, blockers = repair.pending_ticket(c)
    guards.check_replan(c, "repair_sha")
    if blockers:
        repair.park(c, path, blockers, sha)
    c.all["repair_plan"] = ""
    c.all["repair_num"] = ""
    c.log("REPAIR")
    if not path or blockers:
        c.save()
        repair.finish_parking(c)
        return None
    tickets.set_open(path)
    git.commit_file(path, "chore(%s): %s open again after the plan repair" % (c.feature, num))
    c.scheduler().start_ticket(path)
    if started and started != c.get("base") and git.is_ancestor(started, "HEAD"):
        c.st["plan_sha"] = c.get("base")
        c.st["base"] = started
        c.st["level"] = c.base_level()
        c.log("REPAIR-KEPT-START %s" % started[:12])
    return Build.hand_out(c)


def _plan_repair(c, step, ctx):
    stage = ctx.get("stage")
    if stage == "repair":
        ctx["plan_repair"] = True
    elif stage == "after_repair":
        line = after_repair(c)
        return None if line is None else Result(line, True)
    return None


HANDLES = {("run", "handoff"): _handoff, ("run", "plan_repair"): _plan_repair}
