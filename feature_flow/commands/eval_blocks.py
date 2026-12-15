"""The Block Flow summary of eval.json (how many routes who decided and how the changes ended), and the code
health report (conductor/health.py) when the run kept one."""

from pathlib import Path

from feature_flow.conductor import health
from feature_flow.infra import state
from feature_flow.plan import block_progress


def _count(rows, key):
    counts = {}
    for row in rows:
        counts[row[key]] = counts.get(row[key], 0) + 1
    return counts


def summary(top, feature):
    """{"block_flow": {...}} for a run with version 2 evidence, and {"health": {...}} for a run pyrepnix checked."""
    report = health.read(Path(top) / state.STATE_DIR, feature)
    out = {"health": report} if report else {}
    out.update(_block_flow(top, feature))
    return out


def lines(record):
    """The eval text's line for the code health report, if any."""
    return ["  code health: " + health.line(record["health"])] if record.get("health") else []


def _block_flow(top, feature):
    try:
        flow = block_progress.collect(top, feature)
    except (OSError, ValueError):
        return {}
    if "routes" not in flow:
        return {}
    return {"block_flow": {
        "routes": {"total": len(flow["routes"]), "by": _count(flow["routes"], "by")},
        "changes": {"total": len(flow["changes"]),
                    "by_outcome": _count(flow["changes"], "outcome"),
                    "by_class": _count(flow["changes"], "class")}}}
