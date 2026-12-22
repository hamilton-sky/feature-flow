"""Modes: one word that says what kind of work a run is, and sets several run settings at once.

The word comes from SKYWRIGHTS_MODE, else a `Mode:` line in the plan's commands.md (approved with the plan, and
frozen like the rest of it). MODES holds each mode's settings. Its `review` setting is the one place that decides
when reviewers run: `end` (one review of the whole delivery, after the last ticket), `story` (one review at the end
of each story, then one of the whole delivery) or `ticket` (a pair of reviewers on every ticket; only a private test switch, no mode sets it).
A mode only fills settings that are not set: a value in the private channel (envvars.CHANNEL, for tests and
debugging) wins. Only `Gate: off unsafe` in the approved commands.md turns the gate off.
"""

from skywrights.infra import envvars

_STORY = {  # one reviewer per story, then one of the whole delivery
    "review": "story",
    "base_gate": "on",
}

MODES = {
    "fix": {"review": "end"},  # one bug with one cause: one ticket from the diagnosis, one reviewer
    "small": {  # a clear change: no brainstorm, one review of the whole feature at the end, no scouts, longer sessions
        "review": "end",
        "fast": "1",
        "scouts": "off",
        "tickets_per_session": "6",
    },
    "feature": _STORY,  # most work, the default for a new plan
    "careful": {  # auth, tokens, money, data loss, shared core code: the full gate on every ticket, a pair of reviewers per story, shorter sessions
        "gate_full": "1",
        "reviewers": "2",
        "review": "story",
        "base_gate": "on",
        "fast": "0",
        "small_lines": "0",
        "tickets_per_session": "3",
    },
    "explore": _STORY,  # a brainstorm first; the build runs as feature unless the plan says careful
}
ORDER = ("fix", "small", "feature", "careful", "explore")

# Minutes one agent call may run, by mode; commands.md's `Agent timeout:` line replaces it. Not in MODES because a
# mode's settings are filled into the private channel, where they would hide that line.
AGENT_MINUTES = {"fix": 30, "small": 30, "feature": 45, "explore": 45, "careful": 60}

# The names the modes had before 0.76: read no more, but the error says which mode to use.
RENAMED = {"normal": "fix", "fast": "small", "standard": "feature"}


class UnknownMode(ValueError):
    pass


def _word(value):
    return (value or "").strip().strip("`").strip().lower()


def resolve(environ, commands_mode="", commands_profile=""):
    """The run's mode: from SKYWRIGHTS_MODE, else the `Mode:` line; "" for none (a plan from before modes). A
    `Profile:` line is an old plan's: it stops with the mode to use instead."""
    if _word(commands_profile):
        old = _word(commands_profile)
        raise UnknownMode("commands.md's Profile: line is gone: use `Mode: %s`" % RENAMED.get(old, old))
    for value in (environ.get("SKYWRIGHTS_MODE"), commands_mode):
        name = _word(value)
        if not name:
            continue
        if name in MODES:
            return name
        if name in RENAMED:
            raise UnknownMode("the mode must be %s, not %s: use %s" % (", ".join(ORDER), name, RENAMED[name]))
        raise UnknownMode("the mode must be %s, not %s" % (", ".join(ORDER), name))
    return ""


def env_mode(environ):
    """The mode SKYWRIGHTS_MODE names, "" for none or an unknown name."""
    try:
        return resolve({"SKYWRIGHTS_MODE": environ.get("SKYWRIGHTS_MODE")})
    except UnknownMode:
        return ""


def apply(environ, name):
    """Fill the mode's settings into environ's private channel where they are not set; the keys it filled."""
    filled = []
    for key, value in MODES.get(name, {}).items():
        if not envvars.get(key, environ=environ):
            envvars.put(key, value, environ)
            filled.append(key)
    return filled
