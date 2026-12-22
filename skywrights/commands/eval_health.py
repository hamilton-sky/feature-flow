"""The code health report (conductor/health.py) in eval.json, when the run kept one."""

from pathlib import Path

from skywrights.conductor import health
from skywrights.infra import state


def summary(top, feature):
    """{"health": {...}} for a run pyrepnix checked."""
    report = health.read(Path(top) / state.STATE_DIR, feature)
    return {"health": report} if report else {}


def lines(record):
    """The eval text's line for the code health report, if any."""
    return ["  code health: " + health.line(record["health"])] if record.get("health") else []
