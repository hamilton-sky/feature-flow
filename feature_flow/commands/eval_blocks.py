"""The Block Flow summary of eval.json: how many routes who decided and how the changes ended."""

from collections import Counter

from feature_flow.plan import block_progress


def summary(top, feature):
    """{"block_flow": {...}} for a run with version 2 evidence, else {}."""
    try:
        flow = block_progress.collect(top, feature)
    except (OSError, ValueError):
        return {}
    if "routes" not in flow:
        return {}
    return {"block_flow": {
        "routes": {"total": len(flow["routes"]), "by": dict(Counter(row["by"] for row in flow["routes"]))},
        "changes": {"total": len(flow["changes"]),
                    "by_outcome": dict(Counter(row["outcome"] for row in flow["changes"])),
                    "by_class": dict(Counter(row["class"] for row in flow["changes"]))}}}
