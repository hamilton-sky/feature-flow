"""A small run that keeps failing its full suite stops going fast, by itself.

`small` runs fast (batches of small tickets, longer sessions) and reviews once, at the end. When the full suite
fails twice in one run, the plan was lighter on paper than in practice: fast goes off, so tickets are built one at a
time again. The reviews stay as the mode set them. It is logged as MODE-ESCALATE and survives a new session's
`start`. Fast mode the time budget switched on is left alone: the budget is the user's choice.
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
        c.log("MODE-ESCALATE the full suite failed %d times: fast off, tickets are built one at a time again" % red)
    c.save()
