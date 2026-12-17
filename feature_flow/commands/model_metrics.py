"""Collect assignment metadata without retaining prompts, replies or provider diagnostics."""

import json
import math
import re
import time

from feature_flow.commands import model_policy
from feature_flow.infra import usage

_PUBLIC = re.compile(r"(?:gpt-[0-9]{1,3}(?:\.[0-9]{1,3})?(?:-(?:sol|luna|astra|mini|codex|terra|pro))?"
                     r"|(?:claude-)?(?:haiku|sonnet|opus)(?:-[0-9]{1,8}){0,3}|default|custom|unknown)")
_OUTCOMES = ("failed", "completed", "handed_off")


def _model(value):
    return value if isinstance(value, str) and _PUBLIC.fullmatch(value) else "custom"


def start(records, launcher, agent, ticket="-"):
    if not hasattr(launcher, "choice"):
        return None
    choice = launcher.choice(agent)
    row = dict(role=choice.role, tier=choice.tier, provider=choice.provider,
               requested=_model(choice.model or "default"), effort=choice.effort, observed="unknown",
               outcome="handed_off" if launcher.name == "subagent" else "failed")
    if ticket and ticket.isdigit():
        row["ticket"] = ticket
    records.append(row)
    return row, time.monotonic()


def finish(call, launcher, agent, done, top, feature, source):
    if call is None:
        return
    row, started = call
    row["seconds"] = round(time.monotonic() - started, 3)
    try:
        from feature_flow.commands.launch import failed
        if not failed(launcher, done):
            row["outcome"] = "completed"
        used = launcher.usage(done)
        if used:
            model, counts = used
            row["observed"] = _model(model or "unknown")
            if "total" in counts:
                row["tokens"] = counts["total"]
            usage.record(top, feature, agent, row["observed"], counts, source, ticket=row.get("ticket"))
        if launcher.name == "claude":
            cost = json.loads(done.stdout).get("total_cost_usd")
            if _number(cost):
                row["cost_usd"] = cost
    except (OSError, AttributeError, TypeError, ValueError, OverflowError, RecursionError):
        pass  # Missing or malformed usage must not change the result of an agent step.


def _number(value):
    return type(value) in (int, float) and 0 <= value <= 10**12 and math.isfinite(value)


def safe(rows):
    """Revalidate historical records before exporting them to a CI job summary."""
    out = []
    for row in rows if isinstance(rows, list) else ():
        if not isinstance(row, dict):
            continue
        role = row.get("role")
        if not isinstance(role, str) or role not in model_policy.TIER or row.get("outcome") not in _OUTCOMES:
            continue
        provider = row.get("provider")
        clean = dict(role=role, tier=model_policy.TIER[role], outcome=row["outcome"],
                     provider=provider if provider in ("codex", "claude", "fake") else "custom",
                     requested=_model(row.get("requested")), observed=_model(row.get("observed")))
        if row.get("effort") in ("low", "medium", "high"):
            clean["effort"] = row["effort"]
        if isinstance(row.get("ticket"), str) and re.fullmatch("[0-9]{1,8}", row["ticket"]):
            clean["ticket"] = row["ticket"]
        for key in ("tokens", "seconds", "cost_usd"):
            if _number(row.get(key)):
                clean[key] = row[key]
        out.append(clean)
    return out


def lines(rows, markdown):
    result = ["", "Model assignments", ""]
    if markdown:
        result += ["| Role | Tier | Requested | Observed | Outcome | Usage |", "|---|---|---|---|---|---|"]
    for row in rows:
        role = row["role"] + (" #" + row["ticket"] if "ticket" in row else "")
        target = " ".join(filter(None, (row["provider"], row["requested"], row.get("effort"))))
        usage_text = ", ".join(str(row[k]) + unit for k, unit in
                               (("tokens", " tokens"), ("seconds", " s"), ("cost_usd", " USD")) if k in row)
        fields = (role, row["tier"], target, row["observed"], row["outcome"], usage_text or "unknown")
        result.append("| " + " | ".join(fields) + " |" if markdown else "  ".join(fields))
    return result
