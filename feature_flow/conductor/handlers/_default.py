"""The no-op pass-through for every (scope, type) this feature does not move yet."""

_TYPES = ("command", "gate", "run_check", "review", "agent", "when", "decide", "ask_human", "for_each_ticket",
         "parallel", "scout", "consult", "brainstorm", "plan_repair", "handoff", "tester", "acceptance_run",
         "fix_tickets")


def _pass_through(c, step, ctx):
    return None


HANDLES = {(scope, kind): _pass_through for scope in ("pre_plan", "run", "ticket") for kind in _TYPES}
