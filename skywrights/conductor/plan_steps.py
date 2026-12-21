"""`plan-steps`: the pre-plan steps of a mode's version 3 template, one `STEP <id> <type>` line each.

The brainstorm, the plan scouts, the plan, the plan review and the approvals run before a feature's `flow.json`
exists, so the mode's template is their only source. The mode is SKYWRIGHTS_MODE, else the brief's
`Mode:` line, else the plan's commands.md `Mode:` line, else `feature`.
"""

import os
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

from skywrights.plan import commands as plan_commands, modes
from skywrights.plan.block_modes_v3 import mode_flow_v3
from skywrights.plan.block_program import compile_program
from skywrights.plan.tickets import commands_text_value, commands_value
from skywrights.infra import envvars

DEFAULT = "feature"


class PlanStep(NamedTuple):
    """One pre-plan step of a mode's template; `line` is its `STEP <id> <type>` rendering for the CLI."""

    id: str
    type: str

    @property
    def line(self):
        return "STEP %s %s" % (self.id, self.type)


@lru_cache(maxsize=None)
def compiled(mode):
    """The typed pre-plan steps of `mode`, compiled once; a ValueError for a mode the catalog does not have."""
    if mode not in modes.ORDER:
        raise ValueError("the mode must be %s, not %s" % (", ".join(modes.ORDER), mode))
    return tuple(PlanStep(step["id"], step["type"]) for step in compile_program(mode_flow_v3(mode)).pre_plan)


def has(mode, step_id, kind):
    """Whether `mode`'s pre-plan holds the step `step_id` of type `kind`."""
    return PlanStep(step_id, kind) in compiled(mode)


def plan_steps(mode):
    """The `STEP` lines of `mode`'s pre-plan; a ValueError for a mode the catalog does not have."""
    return [step.line for step in compiled(mode)]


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
    folder = Path(envvars.get("dir", environ=environ) or "plans") / feature
    commands = plan_commands.resolve(folder)
    try:
        mode, _ = modes.resolve(environ, written or plan_commands.mode(folder),
                                      commands_value(commands, "Profile"))
    except modes.UnknownProfile as err:
        raise ValueError(str(err)) from err
    return mode or DEFAULT
