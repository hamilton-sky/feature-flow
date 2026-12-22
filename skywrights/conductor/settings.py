"""The run settings, read once from the environment, the profile and commands.md, and MODE_RULES, the one
table of which modes may run together.

Validation stays lazy: Settings reads only what `Conductor.__init__` always read, in the same order, and
each mode rule is asked where its check ran before (`start`, `lane_next`, `batch_for`).
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional, Tuple

from skywrights.plan import brainstorm_mode, commands as plan_commands, modes, tickets
from skywrights.infra import envvars, state
from skywrights.conductor.errors import Stop


MAX_LANES = 4
MAX_BATCH = 5  # most tickets one builder takes at once in fast mode
EACH, END = 1, 0  # gate_every: the full gate and a review after each ticket, or one checkpoint at the end
GATE_DEFAULTS = {"fast": "end", "standard": "batch 3", "careful": "each"}  # a profile's Gate: when the plan names none
MAX_GATE_BATCH = 20
REVIEWS = ("end", "story", "ticket")  # when reviewers run: once at the end, per story then at the end, per ticket


def gate_every(value, profile):
    """commands.md's Gate: line as (gate on, gate_every): gate_every is EACH (1), N for `batch N`, or END (0).
    "" and `on` take the profile's default (each without one); `off unsafe` turns the gate off. A ValueError
    names the forms for any other value."""
    value = " ".join(value.lower().split())
    if value == "off unsafe":
        return False, EACH
    if value in ("", "on"):
        value = GATE_DEFAULTS.get(profile, "each")
    if value == "each":
        return True, EACH
    if value == "end":
        return True, END
    if value.startswith("off"):
        raise ValueError("commands.md's Gate: line turns the gate off only as `Gate: off unsafe`, not %s" % value)
    words = value.split()
    if len(words) == 2 and words[0] == "batch" and words[1].isdigit() and 1 <= int(words[1]) <= MAX_GATE_BATCH:
        return True, int(words[1])
    raise ValueError("commands.md's Gate: line must be each, batch N (N from 1 to %d), end, or off unsafe to turn "
                     "the gate off, not %s" % (MAX_GATE_BATCH, value))


def _env_int(name, default, environ=None):
    value = envvars.get(name, environ=environ)
    try:
        return int(value) if value.strip() else default
    except ValueError:
        raise Stop("the %s setting must be a whole number, not %s" % (name, value))


def _minutes(value, default):
    """commands.md's `Gate timeout:` line as whole minutes (0 for no limit), default without one."""
    try:
        return int(value) if value.strip() else default
    except ValueError:
        raise Stop("commands.md's Gate timeout: line must be a whole number of minutes, not %s" % value)


def _reviewers(environ):
    value = _env_int("reviewers", 1, environ)
    if value not in (1, 2):
        raise Stop("the reviewers setting must be 1 or 2, not %d" % value)
    return value


def _review(environ):
    value = envvars.get("review", "end", environ=environ)
    if value not in REVIEWS:
        raise Stop("the review setting must be %s, not %s" % (", ".join(REVIEWS), value))
    return value


@dataclass(frozen=True)
class Settings:
    root: Path
    profile: str  # the profile that holds the mode's settings, "" for none
    mode: str  # fix, small, feature, careful or explore; "" for none (a plan from before modes)
    filled: Tuple[str, ...]  # the keys the profile filled into the private channel
    max_retries: int
    max_rounds: int
    gate_timeout: int
    gate_on: bool
    gate_every: int  # EACH: checks and a review after each ticket; N: a checkpoint every N tickets; END: at the end
    per_session: int  # tickets_per_session as read; session_limit applies the agent-driver rule
    per_session_given: bool  # tickets_per_session was set, and not by the profile
    small_files: int
    small_lines: int
    batch_size: int
    scouts_on: bool
    relay: bool
    invoke: str
    reviewers: int = 1  # 2: a quality and a ticket reviewer side by side on a ticket's review (review "ticket")
    review: str = "end"  # the mode's review cadence: end, story or ticket (plan.modes)
    base_gate: bool = False  # the whole gate once at the base, before the first ticket
    scout_code: str = "normal"  # off, light, normal or deep: how far the code scouts (flow-scout) look
    scout_web: str = "normal"  # the same for the web scouts (flow-web)
    depth_lock: bool = False  # depth_lock=1: `depth` refuses lighten and remove
    brainstorm_type: str = ""  # the brainstorm's Type: line, "" without one
    brainstorm_helpers: tuple = None  # the helpers its Helpers: line picks; None without one: any, up to the caps
    brainstorm_run_mode: str = ""  # its Mode: line, how the plan will be built; careful raises the helper limits

    @classmethod
    def load(cls, feature, environ=None, *, cwd="."):
        """The settings of feature's run. Stops on the first bad value, in the order the conductor always
        checked them: the profile, the scout levels, then the whole numbers. Fills the profile's settings into environ."""
        environ = os.environ if environ is None else environ
        root = Path(envvars.get("dir", environ=environ) or "plans")
        try:
            commands = Path(cwd) / plan_commands.resolve(root / feature, cwd)
            run_mode, profile = modes.resolve(environ, plan_commands.mode(root / feature, cwd),
                                             tickets.commands_value(commands, "Profile"))
        except modes.UnknownProfile as err:
            raise Stop(str(err))
        filled = modes.apply(environ, profile)
        try:
            plan_gate, every = gate_every(tickets.commands_value(commands, "Gate"), profile)
        except ValueError as err:
            raise Stop(str(err))
        try:
            mode = brainstorm_mode.read(Path(cwd) / root, Path(cwd) / state.STATE_DIR, feature)
            code, web = (brainstorm_mode.level(kind, environ, filled, mode) for kind in brainstorm_mode.KINDS)
        except brainstorm_mode.BadMode as err:
            raise Stop("%s. fix the header of the brainstorm of %s" % (err, feature))
        return cls(
            root=root,
            profile=profile,
            mode=run_mode,
            filled=tuple(filled),
            max_retries=_env_int("max_retries", 2, environ),
            max_rounds=_env_int("max_review_rounds", 3, environ),
            gate_timeout=_env_int("gate_timeout", _minutes(tickets.commands_value(commands, "Gate timeout"), 30), environ),
            gate_on=plan_gate,
            gate_every=every,
            per_session=_env_int("tickets_per_session", 4, environ),
            per_session_given=bool(envvars.get("tickets_per_session", environ=environ))
            and "tickets_per_session" not in filled,
            small_files=_env_int("small_files", 3, environ),
            small_lines=_env_int("small_lines", 60, environ),
            batch_size=min(_env_int("batch", MAX_BATCH, environ), MAX_BATCH),
            scouts_on=(code, web) != ("off", "off"),
            relay=envvars.get("relay", "0", environ=environ) == "1",
            invoke=envvars.get("invoke", environ=environ) or "/skywrights",
            reviewers=_reviewers(environ),
            review=_review(environ),
            base_gate=envvars.get("base_gate", "off", environ=environ) == "on",
            depth_lock=envvars.get("depth_lock", "0", environ=environ) == "1",
            scout_code=code,
            scout_web=web,
            brainstorm_type=mode.get("type", ""),
            brainstorm_helpers=mode.get("helpers"),
            brainstorm_run_mode=mode.get("mode", ""),
        )

    def session_limit(self, driver):
        """Tickets per session for this driver: an agent has no context to refresh between sessions, so it
        gets no handoffs (0) unless tickets_per_session was given for the run itself."""
        if driver == "agent" and not self.per_session_given:
            return 0
        return self.per_session


@dataclass(frozen=True)
class ModeRule:
    name: str
    broken: Callable[[dict], bool]  # the facts -> True when the modes may not run together
    stop: Optional[str]  # the STOP text, filled from the facts, or None when the mode is quietly skipped


MODE_RULES = (
    ModeRule("lanes_range", lambda f: not 1 <= f["lanes"] <= MAX_LANES,
             "lanes must be 1 to %d, not %%(lanes)d" % MAX_LANES),
    ModeRule("lanes_relay", lambda f: f["lanes"] > 1 and f["relay"],
             "relay hands off after every phase, which lanes cannot do. drop one of them"),
    ModeRule("lanes_top", lambda f: f["lanes"] > 1 and f["cwd"] != f["top"],
             "run the conductor from the top of the repo (%(top)s) to use lanes"),
    ModeRule("driver", lambda f: f["driver"] not in ("", "person", "agent"),
             "driver must be person or agent, not %(driver)s"),
    ModeRule("fast", lambda f: f["fast"] not in ("", "0", "1"),
             "fast must be 1 or 0, not %(fast)s"),
    ModeRule("batch", lambda f: (f["size"] < 2 or not f["fast_mode"] or not f["gate_on"] or f["relay"]
                                 or f["lanes"] > 1),
             None),
    ModeRule("stories_lanes", lambda f: bool(f.get("stories")) and f["lanes"] > 1,
             "a single story needs one lane: commands.md's Lanes: above 1 cannot be "
             "used with it. drop the lanes or the Story: lines"),
    ModeRule("stories_relay", lambda f: bool(f.get("stories")) and f["relay"],
             "relay hands off after every phase, which a story's one build cannot do. drop relay or the "
             "Story: lines"),
)


def mode_ok(name, **facts):
    """True when rule name holds for facts; when it is broken, raise its STOP, or return False if it has none."""
    rule = {rule.name: rule for rule in MODE_RULES}[name]
    if not rule.broken(facts):
        return True
    if rule.stop is None:
        return False
    raise Stop(rule.stop % facts)


def check_project_commands(conductor, cwd="."):
    path = plan_commands.project(cwd)
    pinned = conductor.all.get("project_commands_sha")
    # Windows can spell the checkout using either a short or a long directory name.
    try:
        folder = conductor.plan.resolve().relative_to(conductor.top)
    except ValueError as error:
        raise Stop("a shared plan must stay inside the project worktree") from error
    if (plan_commands.resolve(folder, cwd) != plan_commands.project()
            or not path.is_file() or path.is_symlink() or path.parent.is_symlink()):
        raise Stop("restore the approved .skywrights/commands.md and remove any new plan override")
    document = plan_commands.read(path)
    if document.errors or not document.value("Test").strip():
        raise Stop((document.errors or ["project commands.md needs a Test command"])[0])
    if not pinned:
        spec = plan_commands.optional(conductor.plan / "spec.md").text
        for name, expected in ((plan_commands.project(), document.text), (folder / "commands.md", ""),
                               (folder / "spec.md", spec)):
            if expected != conductor.show_head(name):
                raise Stop("commit the approved project commands and plan before starting (%s)" % name)
    written = plan_commands.mode(folder, cwd)
    try:
        approved = modes.resolve({}, written)
    except modes.UnknownProfile as error:
        raise Stop(str(error)) from error
    if approved != (conductor.settings.mode, conductor.settings.profile):
        raise Stop("the effective mode must match the approved project plan mode")
    signature = plan_commands.digest(path) + ":" + written
    if pinned and signature != pinned:
        raise Stop("project commands or plan mode changed since approval. Restore the approved settings")
    conductor.all["project_commands_sha"] = signature
