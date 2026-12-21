"""skywrights config [<feature>] [--all]: the mode, then every setting a run will use, its value and where it came from.

Read-only. It reads the settings the conductor reads (conductor.settings.Settings.load), on a copy of the
environment, so the two cannot disagree. Without a feature it shows what a new plan gets from the template.
"""

import os
import shutil
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from skywrights.infra import envvars, git, state
from skywrights.infra.paths import source_root
from skywrights.plan import commands as plan_commands
from skywrights.conductor import interpreter
from skywrights.conductor.errors import Stop
from skywrights.conductor.handlers.session_steps import handoff_override
from skywrights.infra.block_evidence import KEY
from skywrights.conductor.lane_policy import CAPS as LANE_CAPS
from skywrights.conductor.settings import GATE_DEFAULTS, MAX_LANES, Settings

MODE_SETS = ("fast", "reviewers", "round_review", "base_gate", "gate_full", "batch", "max_retries", "max_review_rounds")
USAGE = "usage: skywrights config [<feature>] [--all]\n"
PLAN_LINES = ("Build", "Test", "Quick", "Lint", "Typecheck", "Security", "Smoke", "Run", "Setup", "Shared", "Sensitive",
              "Acceptance", "Acceptance criteria", "Acceptance existing", "Acceptance missing", "Floor", "Rules", "Floorguard", "Python", "Health", "Model policy", "Gate timeout", "Agent timeout")


def _mode_source(environ, commands):
    if environ.get("SKYWRIGHTS_MODE"):
        return "SKYWRIGHTS_MODE=%s (env)" % environ["SKYWRIGHTS_MODE"]
    for key in ("Mode", "Profile"):
        value = commands.value(key)
        if value:
            return "commands.md (%s: %s)" % (key, value)
    return "none: this plan predates modes and runs as it always did"


def _source(key, user, s):
    """Where one setting's value came from: the private channel, else the mode for a setting the mode governs."""
    if user.get(key) and key not in s.filled:
        return "%s=%s (private)" % (key, user[key])
    if key in s.filled or (s.profile and key in MODE_SETS):
        return "mode %s" % (s.mode or s.profile)
    return "built-in"


def rows(user, s, commands, everything=False, loaded=None, driver=None, program=None):
    """[(setting, value, from)] for the settings s holds, read with the environment user; loaded is the environment
    after Settings.load filled the mode in, for the settings the conductor reads from it as it runs. driver is
    (who drives the run, where that came from), as run_driver gives it."""
    commands = plan_commands.optional(commands)
    mode_from = "mode %s" % (s.mode or s.profile) if s.profile else "built-in"
    out = []
    if s.profile == "fast":
        reviews = "one review of the whole feature at the end"
    else:
        reviews = "two side by side" if s.reviewers == 2 else "one"
    out.append(("reviews per ticket", reviews, _source("reviewers", user, s)))
    out.append(("round review", "on" if s.round_review else "off", _source("round_review", user, s)))
    gate_line = commands.value("Gate")
    if not s.gate_on:
        gate, gate_from = "off (unsafe)", "commands.md (Gate: %s)" % gate_line
    else:
        gate = "each ticket" if s.gate_every == 1 else "at the end" if s.gate_every == 0 else "every %d tickets" \
            % s.gate_every
        gate_from = ("commands.md (Gate: %s)" % gate_line if gate_line
                     else mode_from if s.profile in GATE_DEFAULTS else "built-in")
    out.append(("full gate and review", gate, gate_from))
    out.append(("gate at the base", "on" if s.base_gate else "off", _source("base_gate", user, s)))
    lanes_line = commands.value("Lanes")
    if user.get("lanes"):
        lanes, lanes_from = user["lanes"], "lanes=%s (private)" % user["lanes"]
    elif lanes_line.strip().lower() == "auto":
        lanes = ("1, small tickets in batches of %d" % s.batch_size if s.profile == "fast"
                 else "auto, the plan's width, at most %d" % LANE_CAPS.get(s.profile, MAX_LANES))
        lanes_from = "commands.md (Lanes: auto)"
    elif lanes_line:
        lanes, lanes_from = lanes_line.strip(), "commands.md (Lanes: %s)" % lanes_line.strip()
    else:
        lanes, lanes_from = "1", "built-in"
    out.append(("lanes", lanes, lanes_from))
    scouts = "off" if not s.scouts_on else "code %s, web %s" % (s.scout_code, s.scout_web)
    if user.get("scouts"):
        scouts_from = "scouts=%s (private)" % user["scouts"]
    elif s.brainstorm_type:
        scouts_from = "brainstorm.md (Type: %s)" % s.brainstorm_type
    else:
        scouts_from = _source("scouts", user, s)
    out.append(("scouts", scouts, scouts_from))
    codeintel = user.get("codeintel") or "auto"
    out.append(("codeintel", "off" if codeintel == "off" else "auto, when codeintel doctor passes",
                "codeintel=%s (private)" % codeintel if user.get("codeintel") else "built-in"))
    health = commands.value("Health").strip().lower()
    out.append(("code health", "off" if health == "off" else "on, pyrepnix found" if shutil.which("pyrepnix")
                else "on when pyrepnix is installed", "commands.md (Health: %s)" % health if health else "built-in"))
    driver, driver_from = driver or ("person", "")
    limit = s.session_limit(driver)  # what the conductor uses: an agent driver gets no handoffs unless given
    limit_from = _source("tickets_per_session", user, s)
    if limit != s.per_session:
        limit_from = "the agent driver (%s)" % driver_from
    if program and program.approved:
        # The first handoff that becomes due ends the session. Later by-mode steps inherit c.per_session.
        current, source, due = limit, limit_from, []
        for step in program.run_steps:
            if step["type"] != "handoff":
                continue
            override = handoff_override(s, step)
            if override is not None:
                current, source = override, "approved flow.json (step %s)" % step["id"]
            if current:
                due.append((current, source))
        limit, limit_from = min(due, key=lambda item: item[0], default=(0, source))
    out.append(("tickets per session", str(limit) if limit else "no handoffs", limit_from))
    timeout_line = commands.value("Gate timeout").strip()
    out.append(("gate timeout", "%d min" % s.gate_timeout if s.gate_timeout else "no limit",
                "commands.md (Gate timeout: %s)" % timeout_line if timeout_line and not user.get("gate_timeout")
                else _source("gate_timeout", user, s)))
    budget = user.get("budget", "")
    out.append(("time budget", "%s min" % budget if budget and budget != "off" else "none",
                "budget=%s (private)" % budget if budget else "built-in"))
    if everything:
        out += [("full gate after every ticket", "on" if envvars.get("gate_full", environ=loaded or {}) == "1" else "off", _source("gate_full", user, s)),
                ("most builds or reviews per step", str(s.max_retries), _source("max_retries", user, s)),
                ("most send-backs per ticket", str(s.max_rounds), _source("max_review_rounds", user, s)),
                ("batch size (small)", str(s.batch_size), _source("batch", user, s)),
                ("single review limit, files", str(s.small_files), _source("small_files", user, s)),
                ("single review limit, lines", str(s.small_lines), _source("small_lines", user, s)),
                ("hand off after every phase", "on" if s.relay else "off", _source("relay", user, s)),
                ("plans folder", user.get("dir") or "plans", _source("dir", user, s)),
                ("tickets folder", user.get("tickets") or "tasks", _source("tickets", user, s))]
    return out


@dataclass(frozen=True)
class SavedRun:
    """The read-only inputs needed to load the interpreter's approved program."""
    top: Path
    settings: Settings
    all: dict


def run_driver(user, saved):
    """The private channel's driver, else the one the run saved."""
    if user.get("driver"):
        return user["driver"], "driver=%s (private)" % user["driver"]
    saved = saved.get("driver")
    if saved:
        return saved, "the run's saved driver"
    return "person", "built-in"


def _toplevel():
    """The repository root, or None when git cannot run here (a bare environment on Windows)."""
    try:
        return git.toplevel()
    except OSError:
        return None


def render(feature, user, s, commands, everything=False, loaded=None, driver=None, program=None):
    doc = plan_commands.optional(commands)
    mode = s.mode or ("fix" if s.profile == "normal" else "")
    source = _mode_source(user, doc)
    if commands == plan_commands.project() or commands == plan_commands.project().absolute():
        if not user.get("SKYWRIGHTS_MODE"):
            source = "spec.md" if plan_commands.optional(s.root / feature / "spec.md").value("Mode") else "project default"
    lines = ["%s%-12s %s" % ("Mode: ", mode or "none", source), ""]
    table = [("setting", "value", "from")] + rows(envvars.private(user), s, doc, everything, loaded, driver, program)
    w1 = max(len(r[0]) for r in table)
    w2 = max(len(r[1]) for r in table)
    lines += ["%-*s  %-*s  %s" % (w1, a, w2, b, c) for a, b, c in table]
    present = [key for key in PLAN_LINES if doc.value(key)]
    present += sorted({"Check " + pattern for pattern, _ in doc.checks})
    lines.extend("Invalid: " + error for error in doc.errors)
    lines += ["", "Plan lines: %s" % (", ".join(present) or "none")]
    return "\n".join(lines) + "\n"


def main(argv, out=None, err=None):
    out = out or sys.stdout
    err = err or sys.stderr
    args = list(argv)
    everything = "--all" in args
    args = [a for a in args if a != "--all"]
    if len(args) > 1 or (args and (args[0].startswith("-") or any(c in args[0] for c in "/\\:"))):
        err.write(USAGE)
        return 2
    user = dict(os.environ)
    env = dict(user)
    scratch = None
    try:
        if args:
            feature = args[0]
            plan = Path(envvars.get("dir", environ=env) or "plans") / feature
            if not plan.is_dir():
                err.write("no plan %s here; run skywrights config without a feature to see what a new plan gets\n"
                          % plan.as_posix())
                return 1
            out.write("Feature: %s\n" % feature)
        else:
            feature = "new-plan"
            scratch = Path(tempfile.mkdtemp(prefix="flow-config-"))
            (scratch / feature).mkdir()
            if not plan_commands.project().is_file():
                shutil.copyfile(str(Path(source_root()) / "guides" / "templates" / "commands.md"), str(scratch / feature / "commands.md"))
            envvars.put("dir", str(scratch), environ=env)
            source = ".skywrights/commands.md" if plan_commands.project().is_file() else "the commands.md template"
            out.write("A new plan (from %s)\n" % source)
        s = Settings.load(feature, env)
        top = _toplevel() if args else None
        try:
            saved = state.load(state.state_path(Path(top) / state.STATE_DIR, feature)) if top else {}
        except (OSError, UnicodeError) as err:
            raise Stop("cannot read the run state: %s" % err) from err
        program = interpreter.program_for(SavedRun(top, s, saved)) if KEY in saved else None
        out.write(render(feature, user, s, plan_commands.resolve(s.root / feature), everything, env,
                         run_driver(envvars.private(user), saved), program))
        return 0
    except Stop as stop:
        err.write("skywrights config: %s\n" % stop)
        return 1
    finally:
        if scratch is not None:
            shutil.rmtree(str(scratch), ignore_errors=True)
