"""Resolve lane limits for start and read-only plan previews."""
from pathlib import Path

from feature_flow.conductor.errors import Stop
from feature_flow.conductor.settings import MAX_LANES, Settings, _env_int, mode_ok
from feature_flow.conductor.store import TicketState, busy_lanes
from feature_flow.infra import git, state
from feature_flow.plan import modes, tickets

CAPS = {"careful": 2, "fast": 1}


def serial_reason(env, fast, relay, at_top, story):
    for limited, why in ((fast or env.get("FLOW_FAST") == "1", "fast mode batches tickets"),
                         (relay, "relay mode"), (not at_top, "outside the repository root"),
                         (story, "Story groups require one lane")):
        if limited:
            return why
    return ""


def decide(value, env, *, profile, width, busy, serial):
    """Return (lanes, automatic, reason). Only automatic scheduling may reduce a requested count."""
    value = value.strip().lower()
    if env.get("FLOW_LANES"):
        return _env_int("FLOW_LANES", 1, env), False, "FLOW_LANES=" + env["FLOW_LANES"]
    if not value:
        return 1, False, "no Lanes setting, default 1"
    if value != "auto":
        if not value.isdigit():
            raise Stop("commands.md's Lanes: must be auto or 1 to %d, not %s" % (MAX_LANES, value))
        return int(value), False, "Lanes: " + value
    if busy:
        return busy, True, "resuming occupied lanes"
    if serial:
        return 1, True, serial
    cap = CAPS.get(profile, MAX_LANES)
    mode = modes.OLD_NAMES.get(profile) or "feature"
    return max(1, min(width, cap)), True, "auto, %s limit %d" % (mode, cap)


def preview(commands, cwd, env, width, has_story, plan_dir):
    """Read the local context without creating run state, taking ownership or filling the caller's environment."""
    directory = Path(plan_dir)
    feature = directory.name
    env = dict(env, FLOW_DIR=str(directory.parent))
    here = Path(cwd or ".").resolve()
    settings = Settings.load(feature, env, cwd=here)
    top = Path(git.toplevel(cwd=here) or here).resolve()
    data = state.load(state.state_path(top / state.STATE_DIR, feature))
    held = [int(TicketState(data, lane).get("num") or 0) for lane in busy_lanes(data, MAX_LANES)]
    busy = int(data.get("lanes") or 0) if held else 0
    story = settings.gate_on and has_story
    serial = serial_reason(env, data.get("fast") == "1", settings.relay, here == top, story)
    count, _, reason = decide(tickets.commands_value(commands, "Lanes"), env, profile=settings.profile,
                              width=width, busy=busy, serial=serial)
    mode_ok("lanes_range", lanes=count)
    mode_ok("lanes_relay", lanes=count, relay=settings.relay)
    mode_ok("lanes_top", lanes=count, cwd=here, top=top)
    mode_ok("stories_lanes", stories=story, lanes=count)
    mode_ok("stories_relay", stories=story, relay=settings.relay)
    if busy and count != busy:
        raise Stop("resume with %d lanes while tickets are held" % busy)
    if not held and data.get("phase") in ("build", "review", "ask"):
        held = [int(data["num"])] if data.get("num", "").isdigit() else []
        count = 1
    if story and "Story" not in reason:
        reason += ", Story groups require one lane"
    if held:
        reason += ", %d occupied" % len(held)
    return count, held, reason
