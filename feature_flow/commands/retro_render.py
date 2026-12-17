"""Render the same sanitized retrospective snapshot in the supported formats."""

import json
import re

from feature_flow.commands import model_metrics
from feature_flow.infra import redaction


def render(report, fmt):
    report = redaction.public(report)
    if fmt == "json":
        return json.dumps(report, indent=2, sort_keys=True)
    name = re.sub(r"[^A-Za-z0-9._ -]", "_", report["feature"])
    title = "Feature Flow retrospective — " + name
    lines = ["### " + title, "", "| Metric | Value |", "|---|---|"] if fmt == "markdown" else [title]
    for key, value in report.items():
        if key in ("schema", "feature", "recommendations", "attempts", "next_action", "model_usage"):
            continue
        if key == "stories":
            for story, counts in value.items():
                detail = ", ".join("%s %s" % (k.replace("_", " "), v) for k, v in counts.items())
                lines.append(f"| Story {story} | {detail} |" if fmt == "markdown" else f"Story {story}  {detail}")
            continue
        if isinstance(value, dict):
            value = ", ".join("%s %s" % pair for pair in sorted(value.items())) or "none"
        label = key.replace("_", " ").capitalize()
        lines.append("| %s | %s |" % (label, value) if fmt == "markdown" else "%-24s %s" % (label, value))
    if report.get("model_usage"):
        lines += model_metrics.lines(report["model_usage"], fmt == "markdown")
    if report.get("attempts"):
        lines += ["", "Run attempts", ""]
        for number, attempt in enumerate(report["attempts"], 1):
            detail = [attempt["status"].replace("_", " ")]
            if attempt.get("route"):
                detail.append(attempt["route"])
            if attempt.get("terminal_reason"):
                detail.append(attempt["terminal_reason"].replace("_", " "))
            for field in ("gate_failures", "repair_attempts", "review_round_limit"):
                if field in attempt:
                    detail.append(field.replace("_", " ") + " " + str(attempt[field]))
            lines.append(f"{number}. " + " · ".join(detail))
    if report.get("next_action"):
        evidence = report["next_action"]["evidence"]
        if name == report["feature"]:
            evidence = evidence.replace("<feature>", name)
        if fmt == "markdown" and evidence.startswith(".feature-flow/"):
            path, space, remainder = evidence.partition(" or ")
            evidence = "`" + path + "`" + space + remainder
        lines += ["", "Evidence location", "", evidence]
    if report["recommendations"]:
        lines += ["", "Recommendations", ""] + ["- " + tip for tip in report["recommendations"]]
    return "\n".join(lines)
