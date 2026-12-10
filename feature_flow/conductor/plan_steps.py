"""`plan-steps`: the pre-plan steps of a mode's version 3 template, one `STEP <id> <type>` line each.

The brainstorm, the plan scouts, the plan, the plan review and the approvals run before a feature's `flow.json`
exists, so the mode's template is their only source. The mode is FLOW_MODE (or FLOW_PROFILE), else the brief's
`Mode:` line, else the plan's commands.md `Mode:` line, else `feature`.
"""

import os
from pathlib import Path

from feature_flow.plan import modes
from feature_flow.plan.block_modes_v3 import mode_flow_v3
from feature_flow.plan.block_program import compile_program
from feature_flow.plan.tickets import commands_text_value, commands_value

DEFAULT = "feature"


def plan_steps(mode):
    """The `STEP` lines of `mode`'s pre-plan; a ValueError for a mode the catalog does not have."""
    if mode not in modes.ORDER:
        raise ValueError("the mode must be %s, not %s" % (", ".join(modes.ORDER), mode))
    lines = []
    for step in compile_program(mode_flow_v3(mode)).pre_plan:
        offer = step["type"] == "brainstorm" and step["inputs"].get("offer") is True
        lines.append("STEP %s %s%s" % (step["id"], step["type"], " offer" if offer else ""))
    return lines


def resolve_mode(feature, brief=None, environ=None):
    """The mode `plan-steps` shows for `feature`; a ValueError when the file or the word is not usable."""
    environ = os.environ if environ is None else environ
    if brief is not None:
        try:
            written = commands_text_value(Path(brief).read_text(encoding="utf-8"), "Mode")
        except OSError as err:
            raise ValueError("cannot read the brief %s: %s" % (brief, err.strerror or err)) from err
    else:
        written = ""
    commands = Path(environ.get("FLOW_DIR") or "plans") / feature / "commands.md"
    try:
        mode, _ = modes.resolve(environ, written or commands_value(commands, "Mode"),
                                      commands_value(commands, "Profile"))
    except modes.UnknownProfile as err:
        raise ValueError(str(err)) from err
    return mode or DEFAULT
