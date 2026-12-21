"""The environment Skywrights reads: eight user settings, and one private channel for the rest.

The user settings are the SKYWRIGHTS_* names in USER. Everything else a run needs (tuning values, the session
token and trust digest, what one engine process tells the next) travels in SKYWRIGHTS_INTERNAL, a JSON object
of text values. It is private: the engine fills it for its own child processes (the trust runner, the
conductor, the drive loop), because a child cannot be handed Python arguments and the session token must not
appear in a command line; the tests set it to steer one run. Tuning belongs to commands.md and the mode, so
nothing in the channel is a documented user setting.

Any FLOW_* variable is an error since 0.76.0: `legacy` names them and `refuse_legacy` ends the command with exit 2.
"""

import json
import os
import sys

USER = ("SKYWRIGHTS_HOME", "SKYWRIGHTS_MODE", "SKYWRIGHTS_LAUNCHER", "SKYWRIGHTS_UNATTENDED",
        "SKYWRIGHTS_DRIVE_MINUTES", "SKYWRIGHTS_ON_ASK_USER", "SKYWRIGHTS_ON_REPAIR", "SKYWRIGHTS_MODELS")
CHANNEL = "SKYWRIGHTS_INTERNAL"
# the channel's keys that belong to one session or one call: children that are not the conductor never get them,
# and the trust runner leaves them out of the settings it compares between a step and its replay
SESSION_KEYS = ("session", "trust", "trust_accept", "takeover", "trusted", "trust_step", "trust_step_state")
HIDDEN_KEYS = SESSION_KEYS + ("private_diagnostics",)  # what an agent or a gate command must not see
TABLE = "docs/commands-and-settings.md#from-075-settings"


def legacy(environ=None):
    """The FLOW_* variables set, sorted."""
    return sorted(key for key in (os.environ if environ is None else environ) if key.startswith("FLOW_"))


def refuse_legacy(environ=None, err=None):
    """0 when no FLOW_* variable is set; else say which, and 2."""
    found = legacy(environ)
    if not found:
        return 0
    (err or sys.stderr).write("skywrights: %s %s set, and no FLOW_* variable is read since 0.76.0. unset %s. %s maps "
                              "each old name to its replacement\n" % (
                                  ", ".join(found), "is" if len(found) == 1 else "are",
                                  "it" if len(found) == 1 else "them", TABLE))
    return 2


def private(environ=None):
    """The channel as a dict; empty when it is unset or not a JSON object."""
    raw = (os.environ if environ is None else environ).get(CHANNEL, "")
    try:
        data = json.loads(raw) if raw else {}
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def get(key, default="", environ=None):
    """The channel's text value for key, or default when it is not set."""
    value = private(environ).get(key)
    return default if value is None else str(value)


def put(key, value, environ=None):
    """Set key in the channel; an empty or None value removes it."""
    environ = os.environ if environ is None else environ
    data = private(environ)
    if value is None or value == "":
        data.pop(key, None)
    else:
        data[key] = str(value)
    store(data, environ)


def drop(key, environ=None):
    put(key, None, environ)


def store(data, environ):
    """Write data as the whole channel; an empty one unsets it."""
    if data:
        environ[CHANNEL] = json.dumps(data, sort_keys=True)
    else:
        environ.pop(CHANNEL, None)


def without(environ=None, keys=HIDDEN_KEYS):
    """A copy of environ whose channel has none of keys: the environment for a child that is not the conductor."""
    out = dict(os.environ if environ is None else environ)
    store({k: v for k, v in private(out).items() if k not in keys}, out)
    return out
