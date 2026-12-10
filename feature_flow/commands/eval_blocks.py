"""The Block Flow summary of eval.json: how many routes who decided and how the changes ended."""

from feature_flow.plan import block_progress


def _count(rows, key):
    counts = {}
    for row in rows:
        counts[row[key]] = counts.get(row[key], 0) + 1
    return counts


def summary(top, feature):
    """{"block_flow": {...}} for a run with version 2 evidence, else {}."""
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
