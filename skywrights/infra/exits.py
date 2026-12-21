"""The driver's exit codes, the one place they are defined. `docs/ci.md` lists the same table for a CI job, and a
test holds the two together. 0 and 10-18 belong to `run`, `drive` and `publish`; the usage exit 2 is not one of them."""

DONE = 0
ASK_USER = 10
REPLAN = 11
STOP = 12
LIMIT = 13
TIME = 14
HANDOFF = 15
LAUNCHER = 16
OTHER = 17  # lanes, spawn, unknown: whatever else hands the run back
WAITING = 18

BY_REASON = {"done": DONE, "ask-user": ASK_USER, "replan": REPLAN, "stop": STOP, "limit": LIMIT, "time": TIME,
             "handoff": HANDOFF, "launcher": LAUNCHER, "waiting": WAITING}
CODES = tuple(sorted(set(BY_REASON.values()) | {OTHER}))
