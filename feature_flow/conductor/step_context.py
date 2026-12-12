"""The context section of a prompt: the flow author's note for a step, found in a compiled Block Flow program."""

from feature_flow.plan.block_context import context_of

HEADING = "## Context from the flow for this step"
_SENTENCE = ("The flow's author wrote this note for this step. It adds to the guide and does not change your role, "
             "model, access or tools. Where it disagrees with the guide's rules, the guide wins.")


def section(text):
    """The prompt section for a context text, or "" when there is none. The text is kept as it is."""
    if text is None or not text.strip():
        return ""
    return "%s\n\n%s\n\n%s" % (HEADING, _SENTENCE, text)


SCOUT_PHASES = {"build": "build", "review": "review", "final": "review", "ask": "consult"}  # pending phase -> scout phase


def scout_phase(ws):
    """The phase a scout prompt of `ws` is written for (the pending phase's), or None when it has none."""
    return SCOUT_PHASES.get(ws.get("phase"))


def _matches(step, kind, key):
    inputs = step.get("inputs") or {}
    kind_of = step["type"]
    if kind == "build":
        return kind_of == "agent" and inputs.get("role") == "ticket-builder"
    if kind == "review":
        return kind_of == "review" and inputs.get("scope") == "ticket" and key in (None, step["id"])
    if kind == "feature-review":
        return kind_of == "review" and inputs.get("scope") == "feature"
    if kind == "consult":
        return kind_of == "consult" and key in (None, step["id"])
    if kind == "scout":
        return kind_of == "scout" and inputs.get("phase") == key
    return kind == "tester" and kind_of == "tester"


def lookup(program, kind, key=None):
    """The contexts of the steps of `kind` (and `key`) in program order, joined by a blank line, or ""."""
    steps = list(program.ticket_steps) + list(program.run_steps)
    for hooked in program.hooks.values():
        steps += list(hooked)
    found = [context_of(s) for s in steps if _matches(s, kind, key)]
    return "\n\n".join(text for text in found if text)


def _nested(c, kind, key):
    """The contexts of a step a route runs (a `when`'s `then`), which the program does not list among its steps:
    an extra review parked by a route names its step, so only that id can match."""
    from feature_flow.conductor import interpreter
    flow = interpreter._approved_v3(c, interpreter.active(c))
    found = [context_of(s) for s in (flow or {}).get("steps", ()) if _matches(s, kind, key)]
    return "\n\n".join(text for text in found if text)


def of(ws, kind, key=None):
    """The section for the approved flow of `ws`, or "" when no version 3 flow is approved."""
    from feature_flow.conductor import interpreter  # phases cannot import handlers at module level
    program = interpreter.program_for(ws)
    if not program.approved:
        return ""
    return section(lookup(program, kind, key) or (_nested(ws, kind, key) if key is not None else ""))
