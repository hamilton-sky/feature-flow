"""A small run that keeps failing its full suite gets its per-ticket reviews back, by itself.

`small` defers the reviews of level 1-2 tickets to one review of the whole feature at the end (fast on). That is
cheap while the work goes well. When the full suite fails twice in one run, the plan was lighter on paper than in
practice: fast goes off, so each ticket from then on gets its own review, as in the plan's heavier modes. This is a
stricter change, so it needs no yes; it is logged as MODE-ESCALATE and survives a new session's `start`. Fast
mode the time budget switched on is left alone: the budget is the user's choice.
"""

RED_LIMIT = 2


def after_gate(c, ok, quick):
    """Count a failed full gate in fast mode; at RED_LIMIT, switch fast off for the rest of the run."""
    fast = getattr(c, "fast", None)  # a bare gate handle (tests, tools) has no run to escalate
    if ok or quick or not callable(fast) or not fast() or c.all.get("escalated") or c.all.get("budget_fast"):
        return
    red = c.num_all("red_full") + 1
    c.all["red_full"] = red
    if red >= RED_LIMIT:
        c.all["fast"] = ""
        c.all["escalated"] = "1"
        c.log("MODE-ESCALATE the full suite failed %d times: fast off, each ticket gets its own review again" % red)
    c.save()
