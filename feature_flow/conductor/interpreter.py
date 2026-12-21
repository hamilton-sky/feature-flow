"""Walk the steps of a compiled Block Flow program through their handlers.

`program_for(c)` compiles the approved version 3 flow, or the mode's template when the plan has no
`flow.json` or an approved version 1 or 2 one (those keep `block_routes` at their five boundaries).
`walk(c, scope, ctx)` runs the steps of one scope in program order and returns the first `Result`.
"""

from dataclasses import replace
import json

from feature_flow.conductor import block_admission as admission
from feature_flow.conductor.block_runtime import active
from feature_flow.conductor.errors import Stop
from feature_flow.conductor.handlers import HANDLERS
from feature_flow.plan import block_modes_v3
from feature_flow.plan.block_program import compile_program

_SCOPES = {"pre_plan": "pre_plan", "run": "run_steps", "ticket": "ticket_steps"}


def _approved_v3(c, data):
    """The version 3 flow of the approved run, or None when the approved flow is version 1 or 2.

    The committed flow.json bytes are read once per approval (path, revision and pinned digest name an immutable
    blob), so a new approval that changes the flow reads again."""
    key = (data["path"], data["plan_revision"], data["flow_digest"])
    cache = c.__dict__.setdefault("_flow_blobs", {}) if hasattr(c, "__dict__") else {}
    if key not in cache:
        files = admission.blobs(c, data["path"], data["plan_revision"])
        if admission.pins(files)["flow_digest"] != data["flow_digest"]:
            raise Stop("the approved Block Flow flow.json no longer matches its saved pin")
        cache[key] = files["flow.json"]
    try:
        flow = json.loads(cache[key].decode("utf-8"))
    except (AttributeError, ValueError) as err:
        raise Stop("cannot read the approved Block Flow flow.json: %s" % err) from err
    return flow if isinstance(flow, dict) and flow.get("version") == 3 else None


def program_for(c):
    data = active(c)
    flow = None if data is None else _approved_v3(c, data)
    if flow is not None:
        program = compile_program(flow)
        # Named checks are already scheduled by block_runtime at their approved verification boundary.
        scheduled = {row["id"] for row in data.get("checks", ()) if not row.get("routed")}
        return replace(program, approved=True,
                       run_steps=tuple(s for s in program.run_steps if s["id"] not in scheduled),
                       ticket_steps=tuple(s for s in program.ticket_steps if s["id"] not in scheduled))
    mode = (data["mode"] if data is not None else c.settings.mode) or "fix"
    return compile_program(block_modes_v3.mode_flow_v3(mode))


def walk(c, scope, ctx, *, program=None):
    """Call the handler of each step of `scope`; return the first Result, or None when all pass."""
    if program is None:
        program = program_for(c)
    steps = getattr(program, _SCOPES[scope])
    for step in steps:
        if (scope, step["type"]) not in HANDLERS:
            raise Stop("Block Flow step %s has no handler for type %s" % (step["id"], step["type"]))
    for step in steps:
        result = HANDLERS[(scope, step["type"])](c, step, ctx)
        if result is None:
            continue
        if result.ran and program.approved:
            c.log("BLOCK-STEP %s" % step["id"])
        return result
    return None
