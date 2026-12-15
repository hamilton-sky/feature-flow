"""Token use that the run records itself, for `feature-flow eval` where no Claude Code transcript can be read (a
cloud session, or an orchestrator whose subagents keep no transcript in this repo).

One JSON line per agent in `.feature-flow/state/flow-<feature>.usage`: when, the role, the model, the source
(`drive` for an agent drive started, `usage` for one the orchestrator reported) and the token counts."""

import json
import time
from pathlib import Path

from feature_flow.infra import state

KEYS = ("input", "output", "cache_read", "cache_write", "total")


def path(top, feature):
    return state.file_path(Path(top) / state.STATE_DIR, feature, "usage")


def counts(usage):
    """Our counts from a Claude usage record (`input_tokens` and so on); total is their sum when not given."""
    out = {"input": usage.get("input_tokens"), "output": usage.get("output_tokens"),
           "cache_read": usage.get("cache_read_input_tokens"), "cache_write": usage.get("cache_creation_input_tokens"),
           "total": usage.get("total_tokens")}
    out = {k: int(v) for k, v in out.items() if isinstance(v, (int, float)) and v >= 0}
    if "total" not in out:
        out["total"] = sum(out.get(k, 0) for k in KEYS[:4])
    return out


def record(top, feature, role, model, numbers, source):
    """Append one agent's counts; nothing when it used no tokens or the file cannot be written."""
    if not numbers.get("total"):
        return
    line = {"time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "role": role, "model": model or "unknown",
            "source": source}
    line.update(numbers)
    try:
        target = state.file_path(state.state_dir(top), feature, "usage")
        with open(target, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(line, sort_keys=True) + "\n")
    except OSError:
        pass


def read(top, feature):
    """Every recorded line, oldest first; [] when there is none."""
    try:
        text = path(top, feature).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    out = []
    for line in text.splitlines():
        try:
            item = json.loads(line)
        except ValueError:
            continue
        if isinstance(item, dict) and isinstance(item.get("total"), int):
            out.append(item)
    return out


def summary(items, rows, parse):
    """eval's tokens record from the recorded lines: totals, by model, by role and by ticket (a line goes to the
    ticket of the last log line before it, as with transcripts). rows are the log's (time, ticket, event, detail);
    parse reads an ISO time. None when nothing was recorded."""
    if not items:
        return None
    marks = sorted((t, num) for t, num, _, _ in rows if t is not None)
    total, models, roles, per = {}, {}, {}, {}
    for item in items:
        numbers = {k: item[k] for k in KEYS if isinstance(item.get(k), int)}
        when = parse(item.get("time"))
        num = "-"
        for t, n in marks:
            if when is None or t > when:
                break
            num = n
        for bucket in (total, models.setdefault(item.get("model") or "unknown", {}),
                       roles.setdefault(item.get("role") or "unknown", {}), per.setdefault(num, {})):
            for k, v in numbers.items():
                bucket[k] = bucket.get(k, 0) + v
    sources = sorted({item.get("source") or "unknown" for item in items})
    return {"source": "recorded usage (%s)" % ", ".join(sources), "agents": len(items), "total": total,
            "by_model": models, "by_role": roles, "by_ticket": per,
            "by_ticket_note": "approximate: split by the time between log lines"}


USAGE = "usage: feature-flow usage <feature> <role> <tokens> [<model>]"


def main(argv, top):
    """`feature-flow usage`: the orchestrator records the tokens one of its subagents used (its total)."""
    if len(argv) not in (3, 4) or not argv[2].isdigit() or not state.plain_feature(argv[0]):
        print(USAGE)
        return 2
    feature, role, tokens = argv[0], argv[1], int(argv[2])
    record(top, feature, role, argv[3] if len(argv) == 4 else "", {"total": tokens}, "usage")
    print("OK %s %s %d" % (feature, role, tokens))
    return 0
