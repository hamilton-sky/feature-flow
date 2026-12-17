"""feature-flow config [<feature>] [--all]: the mode, then every setting a run will use, its value and where it came from.

Read-only. It reads the settings the conductor reads (conductor.settings.Settings.load), on a copy of the
environment, so the two cannot disagree. Without a feature it shows what a new plan gets from the template.
"""

import os
import shutil
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from feature_flow.commands import install
from feature_flow.infra import git, state
from feature_flow.plan import commands as plan_commands, modes
from feature_flow.conductor import interpreter
from feature_flow.conductor.errors import Stop
from feature_flow.conductor.handlers.session_steps import handoff_override
from feature_flow.infra.block_evidence import KEY
from feature_flow.conductor.lane_policy import CAPS as LANE_CAPS
from feature_flow.conductor.settings import GATE_DEFAULTS, MAX_LANES, Settings

USAGE = "usage: feature-flow config [<feature>] [--all]\n"
PLAN_LINES = ("Build", "Test", "Quick", "Lint", "Typecheck", "Security", "Smoke", "Run", "Setup", "Shared", "Sensitive",
              "Acceptance", "Acceptance criteria", "Acceptance existing", "Acceptance missing", "Floor", "Rules", "Floorguard", "Python", "Health", "Model policy")


def _mode_source(environ, commands):
    for key in ("FLOW_MODE", "FLOW_PROFILE"):
        if environ.get(key):
            return "%s=%s (env)" % (key, environ[key])
    for key in ("Mode", "Profile"):
        value = commands.value(key)
        if value:
            return "commands.md (%s: %s)" % (key, value)
    return "none: this plan predates modes and runs as it always did"


def _source(key, user, s):
    """Where one FLOW_ setting's value came from: the shell, else the mode for a setting the mode governs."""
    if user.get(key) and key not in s.filled and not (key in modes.RETIRED and s.ignored):
        return "%s=%s (env)" % (key, user[key])
    if key in s.filled or (s.profile and key in modes.RETIRED):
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
    out.append(("reviews per ticket", reviews, _source("FLOW_REVIEWERS", user, s)))
    out.append(("round review", "on" if s.round_review else "off", _source("FLOW_ROUND_REVIEW", user, s)))
    gate_line = commands.value("Gate")
    if not s.gate_on:
        gate, gate_from = "off (unsafe)", "commands.md (Gate: %s)" % gate_line if gate_line else "FLOW_GATE=off (env)"
    else:
        gate = "each ticket" if s.gate_every == 1 else "at the end" if s.gate_every == 0 else "every %d tickets" \
            % s.gate_every
        gate_from = ("commands.md (Gate: %s)" % gate_line if gate_line
                     else mode_from if s.profile in GATE_DEFAULTS else "built-in")
    out.append(("full gate and review", gate, gate_from))
    out.append(("gate at the base", "on" if s.base_gate else "off", _source("FLOW_BASE_GATE", user, s)))
    lanes_line = commands.value("Lanes")
    if user.get("FLOW_LANES"):
        lanes, lanes_from = user["FLOW_LANES"], "FLOW_LANES=%s (env)" % user["FLOW_LANES"]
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
    if user.get("FLOW_SCOUTS"):
        scouts_from = "FLOW_SCOUTS=%s (env)" % user["FLOW_SCOUTS"]
    elif s.brainstorm_type:
        scouts_from = "brainstorm.md (Type: %s)" % s.brainstorm_type
    else:
        scouts_from = _source("FLOW_SCOUTS", user, s)
    out.append(("scouts", scouts, scouts_from))
    codeintel = user.get("FLOW_CODEINTEL") or "auto"
    out.append(("codeintel", "off" if codeintel == "off" else "auto, when codeintel doctor passes",
                "FLOW_CODEINTEL=%s (env)" % codeintel if user.get("FLOW_CODEINTEL") else "built-in"))
    health = commands.value("Health").strip().lower()
    out.append(("code health", "off" if health == "off" else "on, pyrepnix found" if shutil.which("pyrepnix")
                else "on when pyrepnix is installed", "commands.md (Health: %s)" % health if health else "built-in"))
    driver, driver_from = driver or ("person", "")
    limit = s.session_limit(driver)  # what the conductor uses: an agent driver gets no handoffs unless given
    limit_from = _source("FLOW_TICKETS_PER_SESSION", user, s)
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
    out.append(("gate timeout", "%d min" % s.gate_timeout if s.gate_timeout else "no limit",
                _source("FLOW_GATE_TIMEOUT", user, s)))
    budget = user.get("FLOW_BUDGET", "")
    out.append(("time budget", "%s min" % budget if budget and budget != "off" else "none",
                "FLOW_BUDGET=%s (env)" % budget if budget else "built-in"))
    if everything:
        out += [("full gate after every ticket", "on" if (loaded or {}).get("FLOW_GATE_FULL") == "1" else "off", _source("FLOW_GATE_FULL", user, s)),
                ("most builds or reviews per step", str(s.max_retries), _source("FLOW_MAX_RETRIES", user, s)),
                ("most send-backs per ticket", str(s.max_rounds), _source("FLOW_MAX_REVIEW_ROUNDS", user, s)),
                ("batch size (small)", str(s.batch_size), _source("FLOW_BATCH", user, s)),
                ("single review limit, files", str(s.small_files), _source("FLOW_SMALL_FILES", user, s)),
                ("single review limit, lines", str(s.small_lines), _source("FLOW_SMALL_LINES", user, s)),
                ("hand off after every phase", "on" if s.relay else "off", _source("FLOW_RELAY", user, s)),
                ("plans folder", user.get("FLOW_DIR") or "plans", _source("FLOW_DIR", user, s)),
                ("tickets folder", user.get("FLOW_TICKETS") or "tasks", _source("FLOW_TICKETS", user, s))]
    return out


@dataclass(frozen=True)
class SavedRun:
    """The read-only inputs needed to load the interpreter's approved program."""
    top: Path
    settings: Settings
    all: dict


def run_driver(user, saved):
    """The environment overrides the driver saved by the run."""
    if user.get("FLOW_DRIVER"):
        return user["FLOW_DRIVER"], "FLOW_DRIVER=%s (env)" % user["FLOW_DRIVER"]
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
        if not user.get("FLOW_MODE") and not user.get("FLOW_PROFILE"):
            source = "spec.md" if plan_commands.optional(s.root / feature / "spec.md").value("Mode") else "project default"
    lines = ["%s%-12s %s" % ("Mode: ", mode or "none", source), ""]
    table = [("setting", "value", "from")] + rows(user, s, doc, everything, loaded, driver, program)
    w1 = max(len(r[0]) for r in table)
    w2 = max(len(r[1]) for r in table)
    lines += ["%-*s  %-*s  %s" % (w1, a, w2, b, c) for a, b, c in table]
    present = [key for key in PLAN_LINES if doc.value(key)]
    present += sorted({"Check " + pattern for pattern, _ in doc.checks})
    lines.extend("Invalid: " + error for error in doc.errors)
    lines += ["", "Plan lines: %s" % (", ".join(present) or "none")]
    if s.ignored:
        lines.append("Ignored: %s (since 0.44.0 the mode sets these; see docs/modes.md)" % ", ".join(s.ignored))
    if user.get("FLOW_PROFILE") and not user.get("FLOW_MODE"):
        lines.append("Note: FLOW_PROFILE is now FLOW_MODE")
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
            plan = Path(env.get("FLOW_DIR") or "plans") / feature
            if not plan.is_dir():
                err.write("no plan %s here; run feature-flow config without a feature to see what a new plan gets\n"
                          % plan.as_posix())
                return 1
            out.write("Feature: %s\n" % feature)
        else:
            feature = "new-plan"
            scratch = Path(tempfile.mkdtemp(prefix="flow-config-"))
            (scratch / feature).mkdir()
            if not plan_commands.project().is_file():
                shutil.copyfile(str(Path(install.source_root()) / "guides" / "templates" / "commands.md"), str(scratch / feature / "commands.md"))
            env["FLOW_DIR"] = str(scratch)
            source = ".feature-flow/commands.md" if plan_commands.project().is_file() else "the commands.md template"
            out.write("A new plan (from %s)\n" % source)
        s = Settings.load(feature, env)
        top = _toplevel() if args else None
        try:
            saved = state.load(state.state_path(Path(top) / state.STATE_DIR, feature)) if top else {}
        except (OSError, UnicodeError) as err:
            raise Stop("cannot read the run state: %s" % err) from err
        program = interpreter.program_for(SavedRun(top, s, saved)) if KEY in saved else None
        out.write(render(feature, user, s, plan_commands.resolve(s.root / feature), everything, env,
                         run_driver(user, saved), program))
        return 0
    except Stop as stop:
        err.write("feature-flow config: %s\n" % stop)
        return 1
    finally:
        if scratch is not None:
            shutil.rmtree(str(scratch), ignore_errors=True)
