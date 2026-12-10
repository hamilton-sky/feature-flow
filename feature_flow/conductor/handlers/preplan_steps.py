"""The pre-plan steps: pass-throughs that name the command the session runs for each step.

The session drives these before a feature's `flow.json` exists (`plan-steps` lists them), so the walk only
needs a handler for every pre-plan type. A handler never stops the walk: it returns None and, when the caller's
`ctx` is a dict, records the command of its step under `ctx["command"]`.
"""

_BY_ID = {"plan": "plan-prompt", "plan-review": "plan-review-prompt", "plan-approval": "plan-accept"}
_BY_TYPE = {"brainstorm": "brainstorm-prompt", "scout": "plan-scouts"}


def _names(c, step, ctx):
    command = _BY_ID.get(step["id"]) or _BY_TYPE.get(step["type"])
    if command and isinstance(ctx, dict):
        ctx["command"] = command
    return None


HANDLES = {("pre_plan", kind): _names for kind in ("brainstorm", "scout", "agent", "ask_human", "when")}
