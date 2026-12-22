"""Modes: one word that says what kind of work a run is, and sets several run settings at once.

The word comes from SKYWRIGHTS_MODE, else a `Mode:` line in the plan's commands.md, else a `Profile:` line
(approved with the plan, and frozen like the rest of it). Each mode stands on one of the profiles below, which
hold the settings: `fix` on normal, `small` on fast, `feature` and `explore` on standard, `careful` on careful.
The profile's `review` setting is the one place that decides when reviewers run: `end` (one review of the whole
delivery, after the last ticket), `story` (one review at the end of each story, then one of the whole delivery) or
`ticket` (a pair of reviewers on every ticket, careful only).
The old profile names are still read in commands.md (fast is small, standard is feature). A mode only fills
settings that are not set: a value in the private channel (envvars.CHANNEL, for tests and debugging) wins.
Only `Gate: off unsafe` in the approved commands.md turns the gate off.
"""

from skywrights.infra import envvars

PROFILES = {
    "careful": {  # every ticket gets the full gate and its own two reviewers, shorter sessions
        "gate_full": "1",
        "reviewers": "2",
        "review": "ticket",
        "base_gate": "on",
        "fast": "0",
        "small_lines": "0",
        "tickets_per_session": "3",
    },
    "normal": {"review": "end"},
    "standard": {  # one reviewer per story, then one of the whole delivery
        "review": "story",
        "base_gate": "on",
    },
    "fast": {  # one review of the whole delivery at the end, no scouts, longer sessions
        "review": "end",
        "fast": "1",
        "scouts": "off",
        "tickets_per_session": "6",
    },
}

# Minutes one agent call may run, by profile; commands.md's `Agent timeout:` line replaces it. Not in PROFILES because a
# profile's settings are filled into the private channel, where they would hide that line.
AGENT_MINUTES = {"normal": 30, "fast": 30, "standard": 45, "careful": 60}

MODES = {  # the mode -> the profile that holds its settings
    "fix": "normal",  # one bug with one cause: one ticket from the diagnosis, one reviewer
    "small": "fast",  # a clear change: no brainstorm, one review of the whole feature at the end
    "feature": "standard",  # most work, the default for a new plan
    "careful": "careful",  # auth, tokens, money, data loss, shared core code
    "explore": "standard",  # a brainstorm first; the build runs as feature unless the plan says careful
}
ORDER = ("fix", "small", "feature", "careful", "explore")
OLD_NAMES = {"fast": "small", "standard": "feature", "careful": "careful", "normal": ""}  # a profile -> its mode


class UnknownProfile(ValueError):
    pass


def _word(value):
    return (value or "").strip().strip("`").strip().lower()


def resolve(environ, commands_mode="", commands_profile=""):
    """(mode, profile) of a run: the mode's name ("" for an old `Profile: normal`, or for none) and the name of
    the profile that holds its settings ("" for none)."""
    for value in (environ.get("SKYWRIGHTS_MODE"), commands_mode, commands_profile):
        name = _word(value)
        if not name:
            continue
        if name in MODES:
            return name, MODES[name]
        if name in PROFILES:
            return OLD_NAMES[name], name
        raise UnknownProfile("the mode must be %s, not %s" % (", ".join(ORDER), name))
    return "", ""


def pick(environ, commands_profile):
    """The profile's name, or "" for none: commands_profile may be a mode or a profile name."""
    return resolve(environ, commands_profile)[1]


def env_profile(environ):
    """The profile SKYWRIGHTS_MODE names, "" for none or an unknown name."""
    try:
        return resolve({"SKYWRIGHTS_MODE": environ.get("SKYWRIGHTS_MODE")})[1]
    except UnknownProfile:
        return ""


def apply(environ, name):
    """Fill the profile's settings into environ's private channel where they are not set; the keys it filled."""
    filled = []
    for key, value in PROFILES.get(name, {}).items():
        if not envvars.get(key, environ=environ):
            envvars.put(key, value, environ)
            filled.append(key)
    return filled
