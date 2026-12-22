"""Token use that the run records itself, for `retro --eval` where no Claude Code transcript can be read (a
cloud session, or an orchestrator whose subagents keep no transcript in this repo).

One JSON line per agent in `.skywrights/state/flow-<feature>.usage`: when, the role, the model, the source
(`drive` for an agent drive started, `usage` for one the orchestrator reported) and the token counts."""

import json
import time
from pathlib import Path

from skywrights.infra import state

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


def record(top, feature, role, model, numbers, source, ticket=None):
    """Append one agent's counts (and the ticket it worked on, when known); nothing when it used no tokens or the
    file cannot be written."""
    if not numbers.get("total"):
        return
    line = {"time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "role": role, "model": model or "unknown",
            "source": source}
    if ticket and ticket != "-":
        line["ticket"] = ticket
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
    ticket it names, else to the ticket of the last log line before it, as with transcripts). rows are the log's
    (time, ticket, event, detail); parse reads an ISO time. None when nothing was recorded."""
    if not items:
        return None
    marks = sorted((t, num) for t, num, _, _ in rows if t is not None)
    total, models, roles, per = {}, {}, {}, {}
    for item in items:
        numbers = {k: item[k] for k in KEYS if isinstance(item.get(k), int)}
        when = parse(item.get("time"))
        num = item.get("ticket") if isinstance(item.get("ticket"), str) else "-"
        for t, n in marks if num == "-" else ():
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


def flow_tokens(seen, recorded):
    """eval's tokens: the flow's own. What the run recorded (drive's agents, `retro --usage`) wins over seen,
    the Claude Code transcripts, which also hold the session that drove the run: they go under with_driver."""
    if not recorded:
        return seen
    if seen:
        recorded["with_driver"] = {"source": seen["source"], "files": seen["files"], "total": seen["total"],
                                   "by_model": seen["by_model"]}
    return recorded


def _whole(total, files):
    return "%d input, %d output, %d cache read, %d cache write (from %d transcript file(s))" % (
        total.get("input", 0), total.get("output", 0), total.get("cache_read", 0), total.get("cache_write", 0), files)


def eval_lines(tok):
    """eval's summary lines for its tokens record."""
    if not tok:
        return ["  tokens: not found (no Claude Code transcripts for this repo in the run window, and no recorded "
                "usage: drive records its agents, `skywrights retro <feature> --usage` records a subagent's)"]
    if "agents" not in tok:
        return ["  tokens: " + _whole(tok["total"], tok["files"])]
    roles = sorted(((role, n.get("total", 0)) for role, n in tok["by_role"].items()), key=lambda kv: -kv[1])
    out = ["  tokens: %d in all (%s) from %d agent(s) the run recorded (%s)" % (
        tok["total"].get("total", 0), ", ".join("%s %d" % kv for kv in roles), tok["agents"], tok["source"])]
    driver = tok.get("with_driver")
    if driver:
        out.append("  tokens with the driving session: " + _whole(driver["total"], driver["files"]))
    return out


USAGE = "usage: skywrights retro <feature> --usage [<role> <tokens> [<model>]]"


def show(items, feature):
    """The recorded usage of a run, one line per role and per model, then the total."""
    if not items:
        return "no recorded usage for %s yet (drive records its agents; `skywrights retro %s --usage <role> <tokens>` " \
               "records a subagent's)" % (feature, feature)
    got = summary(items, [], lambda value: None)
    lines = ["usage for %s: %d agent(s), %d tokens (%s)" % (feature, got["agents"], got["total"].get("total", 0),
                                                         got["source"])]
    for title, key in (("role", "by_role"), ("model", "by_model"), ("ticket", "by_ticket")):
        for name, n in sorted(got[key].items(), key=lambda kv: -kv[1].get("total", 0)):
            if key == "by_ticket" and list(got[key]) == ["-"]:
                break
            lines.append("  %s %s: %d tokens%s" % (title, name, n.get("total", 0),
                                                    ", %d output" % n["output"] if "output" in n else ""))
    return "\n".join(lines)


def main(argv, top):
    """`skywrights retro <feature> --usage` prints what the run recorded; with a role and a count, the orchestrator records
    the tokens one of its subagents used (its total)."""
    if len(argv) == 1 and state.plain_feature(argv[0]):
        print(show(read(top, argv[0]), argv[0]))
        return 0
    if len(argv) not in (3, 4) or not argv[2].isdigit() or not state.plain_feature(argv[0]):
        print(USAGE)
        return 2
    feature, role, tokens = argv[0], argv[1], int(argv[2])
    record(top, feature, role, argv[3] if len(argv) == 4 else "", {"total": tokens}, "usage")
    print("OK %s %s %d" % (feature, role, tokens))
    return 0
