"""feature-flow eval <feature>: record what a run cost and what it caught, for a field run.

usage: feature-flow eval <feature> [--later] [--out DIR] [--claude-home DIR]
Reads the run log and state in .feature-flow/state/, the plan's tickets, and, when it finds them, the
Claude Code session transcripts of this repo (for tokens). Writes <out>/eval.json, and the first time
<out>/eval-verdict.md, a short form you fill in: was the plan right, what did you fix by hand, and was
each catch real or a false alarm. Run it again after filling the form and eval.json carries your answers.
When the agents asked codeintel (feature_flow/conductor/codeintel.py), the record counts their queries and what they said
of each answer, and the form asks whether it helped.
--later also looks at the commits made after the run for fixes and reverts on the files each ticket
touched: run it a week or two after the feature is done. <out> is plans/<feature>/ unless --out is given,
so the record is committed with the plan and survives a cloud session. Nothing is sent anywhere.
"""

import bisect
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from feature_flow import __version__
from feature_flow.commands import eval_blocks, eval_counts, stop_kinds
from feature_flow.commands.log_summary import (  # noqa: F401  (the log readers moved to log_summary; callers still say evaluate.timed)
    BACK_AT_REVIEW, CATCHES, PHASE_OF, VERIFIED, catch_ids, finding_to_fix, parse_time, rebuilds_by_lane, run_summary,
    spread, timed, timing)
from feature_flow.conductor import codeintel, lanes
from feature_flow.plan import brainstorm_mode, tickets
from feature_flow.infra import git, redaction, state, suggest, usage

USAGE = "usage: feature-flow eval <feature> [--later] [--out DIR] [--claude-home DIR] [--compare <eval.json> ...]"
VERDICT_FILE = "eval-verdict.md"
PLAN_ANSWERS = ("right", "partly", "wrong")
FIX_WORDS = re.compile(r"\b(fix(es|ed)?|revert(s|ed)?|bug|hotfix|regression)\b", re.I)


def driver(rows, run_state):
    """Who drove the run: "agent" or "person", from the log's DRIVER- lines (the last start wins), else the state."""
    found = [event[len("DRIVER-"):].lower() for _, _, event, _ in rows if event.startswith("DRIVER-")]
    return found[-1] if found else (run_state.get("driver") or "person")


def settled_at_plan(plan_dir, built):
    """The tickets resolved without ever being built in a run: settled when the plan was approved."""
    found = []
    for path in tickets.ticket_files(tickets.ticket_folder(plan_dir)):
        num = tickets.number(path)
        if num not in built and tickets.status(path) in tickets.DONE + ("wontfix",):
            found.append(num)
    return found


def followups(plan_dir):
    """The items in the plan's followups.md: its `- ` lines."""
    text = state.read_text(plan_dir / "followups.md") or ""
    return sum(1 for line in text.splitlines() if line.startswith("- "))


# ---- tokens, from Claude Code's session transcripts ------------------------------

def claude_home(explicit=None):
    if explicit:
        return Path(explicit)
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")


def _inside(cwd, top):
    try:
        Path(cwd).resolve().relative_to(top)
        return True
    except (ValueError, OSError):
        return False


def records(home, top, window):
    """(file, record) for each transcript record written in this repo during the run, from Claude Code's session
    transcripts (and their subagents'). Nothing when there is no window or no transcripts."""
    projects = Path(home) / "projects"
    if window is None or not projects.is_dir():
        return
    start, end = window
    since = start.timestamp() - 60
    top = Path(top).resolve()
    for path in projects.rglob("*.jsonl"):
        try:
            if path.stat().st_mtime < since:
                continue
            handle = open(path, encoding="utf-8", errors="replace")
        except OSError:
            continue
        with handle:
            for line in handle:
                if '"message"' not in line:
                    continue
                try:
                    item = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(item, dict) or not isinstance(item.get("message"), dict):
                    continue
                if not _inside(item.get("cwd") or "", top):
                    continue
                when = parse_iso(item.get("timestamp"))
                if when is None or when < start or when > end:
                    continue
                yield path, item


def tokens(found, rows):
    """Token use of the records found (read once, each message counted once), split per ticket by the last log line
    before each record (approximate; with lanes the slices overlap and the caller drops it). None if nothing."""
    marks = sorted((t, num) for t, num, _, _ in rows if t is not None)
    times = [t for t, _ in marks]
    seen, total, models, per, files = set(), {}, {}, {}, set()
    for path, item in found:
        message = item["message"]
        usage = message.get("usage")
        if not isinstance(usage, dict):
            continue
        key = (message.get("id"), item.get("requestId"))
        if key != (None, None):
            if key in seen:
                continue
            seen.add(key)
        files.add(path)
        counts = {
            "input": int(usage.get("input_tokens") or 0),
            "output": int(usage.get("output_tokens") or 0),
            "cache_read": int(usage.get("cache_read_input_tokens") or 0),
            "cache_write": int(usage.get("cache_creation_input_tokens") or 0),
        }
        add(total, counts)
        add(models.setdefault(message.get("model") or "unknown", {}), counts)
        at = bisect.bisect_right(times, parse_iso(item.get("timestamp")))  # the last mark at or before it
        add(per.setdefault(marks[at - 1][1] if at else "-", {}), counts)
    if not total:
        return None
    return {"source": "claude-code transcripts", "files": len(files), "total": total, "by_model": models,
            "by_ticket": per, "by_ticket_note": "approximate: split by the time between log lines"}


def parse_iso(value):
    if not isinstance(value, str):
        return None
    try:
        return datetime.strptime(value[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def add(into, counts):
    for key, value in counts.items():
        into[key] = into.get(key, 0) + value


# ---- the human verdict ---------------------------------------------------------------

def verdict_template(feature, catches, driven_by="person", asked_codeintel=False):
    minutes = ("minutes-of-your-time: (roughly, answering questions and reviewing)" if driven_by != "agent" else
               "minutes-of-your-time: (an agent drove this run: only the minutes you spent yourself, 0 if none)")
    lines = [
        "# Eval verdict: %s" % feature,
        "",
        "Fill in after the run, then run `feature-flow eval %s` again. One answer after each colon." % feature,
        "",
        "plan: (right | partly | wrong: did the tickets build what you wanted?)",
        "hand-fixes: (how many changes you made by hand after DONE, 0 if none)",
        "would-use-again: (yes | no)",
        minutes,
        "note: ",
    ]
    if asked_codeintel:
        lines += ["codeintel: (helped | no difference | misled: did codeintel's answers help this run?)",
                  "codeintel-note: (an answer it got wrong or could not give, for a codeintel issue)"]
    lines += [
        "",
        "## Catches",
        "",
        "Each check that sent work back. Answer real (a true problem) or false (a false alarm).",
        "",
    ]
    lines += ["%s: " % c for c in catches] or ["(none in this run)"]
    return "\n".join(lines) + "\n"


def read_verdict(path):
    """The filled-in answers, or None when the form is missing or untouched."""
    text = state.read_text(path)
    if text is None:
        return None
    answers, catches = {}, {}
    for line in text.splitlines():
        key, sep, value = line.partition(":")
        value = value.strip()
        if not sep or not value or value.startswith("("):
            continue
        key = key.strip()
        if re.match(r"^\S+ [A-Z-]+ \d+$", key):
            word = re.match(r"[a-z]*", value.lower()).group(0)
            if word in ("real", "false"):
                catches[key] = word
        elif key in ("plan", "hand-fixes", "would-use-again", "minutes-of-your-time", "note", "codeintel",
                     "codeintel-note"):
            answers[key.replace("-", "_")] = value
    if "plan" in answers and answers["plan"].split()[0].lower() not in PLAN_ANSWERS:
        answers["plan_unrecognised"] = answers.pop("plan")
    if not answers and not catches:
        return None
    if catches:
        answers["catches"] = catches
        answers["false_alarms"] = sum(1 for v in catches.values() if v == "false")
        answers["real_catches"] = sum(1 for v in catches.values() if v == "real")
    return answers


# ---- defects found later -----------------------------------------------------------

def later(plan_dir, end):
    """Commits after the run that look like fixes or reverts, on the paths each ticket touched."""
    if end is None:
        return None
    since = end.strftime("%Y-%m-%dT%H:%M:%SZ")
    found = {}
    for path in tickets.ticket_files(tickets.ticket_folder(plan_dir)):
        patterns = lanes.touches(Path(path).read_text(encoding="utf-8", errors="replace")) or []
        paths = [":(glob)" + (p + "**" if p.endswith("/") else p) for p in patterns]
        if not paths:
            continue
        result = git._git("log", "--since=" + since, "--format=%h %s", "--", *paths, check=False)
        hits = [l for l in result.stdout.splitlines() if FIX_WORDS.search(l.split(" ", 1)[-1])]
        if hits:
            found[tickets.number(path)] = hits[:20]
    return {"since": since, "fix_commits": found,
            "note": "commit subjects with fix, revert, bug or regression on each ticket's Touches paths"}


def brainstorm(plan_dir, rows=()):
    """{"picked_by": "person"|"agent", "helpers": {helper: count}, "type": its Type: line} when the plan was
    brainstormed first (plans/<feature>/brainstorm.md), else None."""
    path = Path(plan_dir) / "brainstorm.md"
    if not path.is_file():
        return None
    text = path.read_text(encoding="utf-8", errors="replace")
    line = next((l for l in text.splitlines() if l.startswith("Picked by:")), "")
    picked = line[len("Picked by:"):].strip().lower()
    helpers = {}
    for _, _, event, _ in rows:
        if event.startswith("BRAINSTORM-"):
            name = event[len("BRAINSTORM-"):].lower()
            helpers[name] = helpers.get(name, 0) + 1
    try:
        kind = brainstorm_mode.parse(text).get("type", "standard")
    except brainstorm_mode.BadMode:
        kind = "unknown"
    return {"picked_by": picked if picked in ("person", "agent") else "unknown", "helpers": helpers, "type": kind,
            "credit": brainstorm_mode.credit(text)}


def wakes(folder, feature):
    """The WAKE lines of drive's progress log in the state folder, counted by reason; None without the log."""
    path = Path(folder) / ("progress-%s.log" % feature)
    text = state.read_text(path) if path.is_file() and not path.is_symlink() else None
    if text is None:
        return None
    by_reason = {}
    for line in text.splitlines():
        parts = line.split(" ", 2)
        if len(parts) == 3 and parts[1] == "WAKE" and parts[2].partition(":")[0]:
            reason = parts[2].partition(":")[0]
            by_reason[reason] = by_reason.get(reason, 0) + 1
    return {"total": sum(by_reason.values()), "by_reason": by_reason}


# ---- the command -----------------------------------------------------------------------

def build(feature, top, out_dir, home, with_later):
    folder = Path(top) / state.STATE_DIR
    text = state.read_text(state.log_path(folder, feature))
    if text is None:
        return None
    rows = timed(text)
    per, totals, human, window = run_summary(rows)
    run_state = state.load(state.state_path(folder, feature))
    spent = run_state.get("spent", "")
    plan_dir = Path(top) / os.environ.get("FLOW_DIR", "plans") / feature
    driven_by = driver(rows, run_state)
    asked = []  # only the records that can hold a codeintel query or verdict line, for codeintel.use

    def passing():  # one streaming pass over the transcripts
        for path, item in records(home, top, window):
            asked.extend([item] if codeintel.mentions(item) else [])
            yield path, item
    used = tokens(passing(), rows)
    totals["settled_at_plan"] = settled_at_plan(plan_dir, per)
    totals["followups"] = followups(plan_dir)
    record = {
        "feature": feature,
        "feature_flow": __version__,
        "generated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "window": [w.strftime("%Y-%m-%dT%H:%M:%SZ") for w in window] if window else None,
        "active_minutes": int(spent) // 60 if spent.isdigit() else None,
        "totals": totals,
        "tickets": per,
        "driver": driven_by,
        "brainstorm": brainstorm(plan_dir, rows),
        "you": human,
        "tokens": usage.flow_tokens(used, usage.summary(usage.read(top, feature), rows, parse_iso)),
        "codeintel": codeintel.merge(codeintel.use(asked),
                                     codeintel.kept(state.file_path(folder, feature, "codeintel"))),
        "timing": timing(rows, per),
        "verdict": read_verdict(out_dir / VERDICT_FILE),
        "wakes": wakes(folder, feature),
    }
    record.update(eval_blocks.summary(top, feature))
    if record["tokens"] and totals["lanes"]:
        record["tokens"].pop("by_ticket", None)
        record["tokens"]["by_ticket_note"] = "not split: lanes ran tickets at the same time"
    if with_later:
        record["later"] = later(plan_dir, window[1] if window else None)
    return record, catch_ids(rows)


def render(record, out_dir, wrote_form):
    t = record["totals"]
    lines = ["eval for %s: %d ticket(s), %d build(s), %d review(s), %d catch(es)%s%s"
             % (record["feature"], t["tickets"], t["builds"], t["reviews"], t["catches"],
                ", gate off (unsafe)" if t.get("gate_off") else "",
                ", floor relaxed: %s" % ", ".join(t["floor_relaxed"]) if t.get("floor_relaxed") else "")]
    if t.get("rebuilds_by_lane"):
        lines.append("  rebuilds after a merge conflict, by lane: " + ", ".join(
            "lane %s x%d" % kv for kv in sorted(t["rebuilds_by_lane"].items())))
    if t["catches_by_check"]:
        lines.append("  caught by: " + ", ".join("%s x%d" % kv for kv in sorted(t["catches_by_check"].items())))
    counted = eval_counts.line(t)
    if counted:
        lines.append(counted)
    if t.get("mode_fit") or t.get("mode_escalations"):
        lines.append("  mode fit at the plan: %s; escalated mid-run: %d" % (t.get("mode_fit") or "not checked",
                                                                          t.get("mode_escalations", 0)))
    lines.append("  reworked: %s" % (", ".join(t["reworked"]) or "none"))
    if t.get("settled_at_plan"):
        lines.append("  settled at plan approval (never built): %s" % ", ".join(t["settled_at_plan"]))
    lines.append("  follow-ups: %d in followups.md%s" % (t.get("followups", 0), ", %d deferred check(s)"
                                                         % t["deferred_checks"] if t.get("deferred_checks") else ""))
    if record.get("brainstorm"):
        used = record["brainstorm"].get("helpers") or {}
        kind = record["brainstorm"].get("type", "standard")
        lines.append("  brainstorm: yes%s, the option picked by %s, %s" % (
            "" if kind == "standard" else " (%s)" % kind, record["brainstorm"]["picked_by"], ", ".join(
            "%s x%d" % kv for kv in sorted(used.items())) or "no helpers"))
        credit = record["brainstorm"].get("credit") or {}
        named = sorted(set(used) | set(credit.get("ideas") or {}))
        if credit.get("ideas"):
            lines.append("  helpers' ideas (asked, ideas, in the pick): " + ", ".join(
                "%s %d/%d/%d" % (n, used.get(n, 0), credit["ideas"].get(n, 0), (credit.get("chosen") or {}).get(n, 0))
                for n in named))
    lines.append("  active minutes: %s" % (record["active_minutes"] if record["active_minutes"] is not None else "unknown"))
    tm = record.get("timing")
    if tm:
        lines.append("  wall clock: %d min (%s)" % (tm["wall_minutes"], ", ".join(
            "%s %d" % kv for kv in sorted(tm["by_phase"].items(), key=lambda kv: -kv[1]))))
        if tm["slowest"]:
            lines.append("  slowest ticket: %(ticket)s, %(minutes)d min, most of it in %(most_in)s" % tm["slowest"])
        if tm["full_test_runs"]:
            lines.append("  whole Test runs by the gate: " + ", ".join("%s x%d" % kv for kv in tm["full_test_runs"].items()))
        if tm.get("gate_minutes"):
            lines.append("  gate minutes by command: " + ", ".join("%s %s" % kv for kv in tm["gate_minutes"].items()))
        for key, what in (("gate_runs", "gate runs"), ("testfirst_runs", "test-first checks")):
            if tm.get(key):
                lines.append("  %s: %d, median %s, longest %s" % (what, tm[key]["runs"], clock(tm[key]["median_seconds"]),
                                                                clock(tm[key]["longest_seconds"])))
        fix = tm.get("finding_to_fix")
        if fix:
            lines.append("  finding to fix: %d finding(s), median %s min back at review, median %s min to a pass "
                         "(longest %s), %d still open" % (fix["findings"], _num(fix["median_to_review_minutes"]),
                                                          _num(fix["median_to_fix_minutes"]),
                                                          _num(fix["longest_to_fix_minutes"]), fix["open"]))
    lines.extend(usage.eval_lines(record["tokens"]))
    ci = record.get("codeintel")
    if ci:
        lines.append("  codeintel: %d quer%s (%s); the agents said %s" % (
            sum(ci["queries"].values()), "y" if sum(ci["queries"].values()) == 1 else "ies",
            ", ".join("%s x%d" % kv for kv in sorted(ci["queries"].items())) or "none seen",
            ", ".join("%s x%d" % (v, ci["said"][v]) for v in codeintel.VERDICTS if ci["said"].get(v)) or "nothing"))
    lines += eval_blocks.lines(record)
    you = record["you"]
    if you.get("guided_stops"):
        lines.append("  guided stops: %d (%s; the aim is 3 or fewer)" % (len(you["guided_stops"]), ", ".join(you["guided_stops"])))
    lines.append("  %s: %d stop(s)%s, %d question(s), %d handoff(s), %d reset(s)"
                 % ("needed the driving agent (not you)" if record.get("driver") == "agent" else "needed you",
                    len(you["stops"]), stop_kinds.note(you.get("stops_by_kind") or {}), you["questions_to_user"],
                    you["handoffs"], you["resets"]))
    verdict = record["verdict"]
    if verdict:
        lines.append("  your verdict: plan %s, %s hand fix(es), %s real catch(es), %s false alarm(s)"
                     % (verdict.get("plan", "?"), verdict.get("hand_fixes", "?"),
                        verdict.get("real_catches", "?"), verdict.get("false_alarms", "?"))
                     + (", codeintel %s" % verdict["codeintel"] if verdict.get("codeintel") else ""))
    elif wrote_form:
        lines.append("  fill in %s, then run eval again" % (out_dir / VERDICT_FILE))
    else:
        lines.append("  your verdict: not filled in yet (%s)" % (out_dir / VERDICT_FILE))
    if "later" in record:
        later_part = record["later"]
        hits = later_part["fix_commits"] if later_part else {}
        lines.append("  fixes since the run: %s" % (", ".join("%s x%d" % (n, len(h)) for n, h in sorted(hits.items())) or "none"))
    lines.append("wrote %s" % (out_dir / "eval.json"))
    return "\n".join(lines) + "\n"


def clock(seconds):
    return "%dm%02ds" % divmod(int(round(seconds)), 60)


def _num(value):
    return "?" if value is None else ("%g" % value)


def main(argv, out=None, err=None):
    out = out or sys.stdout
    err = err or sys.stderr
    args, out_dir, home, with_later, others = [], None, None, False, []
    rest = list(argv)
    while rest:
        arg = rest.pop(0)
        if arg == "--later":
            with_later = True
        elif arg == "--compare" and rest:
            while rest and not rest[0].startswith("-"):
                others.append(rest.pop(0))
        elif arg in ("--out", "--claude-home") and rest:
            value = rest.pop(0)
            if arg == "--out":
                out_dir = value
            else:
                home = value
        elif arg.startswith("-"):
            err.write(USAGE + "\n")
            return 2
        else:
            args.append(arg)
    if len(args) != 1:
        err.write(USAGE + "\n")
        return 2
    feature = args[0]
    top = git.toplevel()
    if top is None:
        err.write("not inside a git repo\n")
        return 2
    out_dir = Path(out_dir) if out_dir else Path(top) / os.environ.get("FLOW_DIR", "plans") / feature
    built = build(feature, top, out_dir, claude_home(home), with_later)
    if built is None:
        path = state.log_path(Path(top) / state.STATE_DIR, feature)
        err.write("no run log for %s (%s)\n" % (feature, path))
        err.write(suggest.hint(feature, [p.name[5:-4] for p in path.parent.glob("flow-*.log")]))
        return 2
    record, catches = built
    record = redaction.public(record, os.environ.get("FLOW_SESSION"))
    out_dir.mkdir(parents=True, exist_ok=True)
    form = out_dir / VERDICT_FILE
    wrote_form = not form.exists()
    if wrote_form:
        form.write_text(verdict_template(feature, catches, record["driver"], bool(record["codeintel"])),
                        encoding="utf-8")
    (out_dir / "eval.json").write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    out.write(render(record, out_dir, wrote_form))
    if others:
        out.write(compare(record, others, err))
    return 0


def compare(record, paths, err):
    """A table of this run beside earlier runs' eval.json files: wall clock, where it went, builds, reviews,
    catches and stops, so a change to the flow can be seen to save time or not."""
    runs = [("this run", record)]
    for path in paths:
        try:
            runs.append((path, json.loads(Path(path).read_text(encoding="utf-8"))))
        except (OSError, ValueError) as problem:
            err.write("cannot read %s: %s\n" % (path, problem))
    lines = ["compare:"]
    for name, rec in runs:
        t, tm = rec.get("totals", {}), rec.get("timing") or {}
        phases = tm.get("by_phase", {})
        lines.append("  %s: %s, %s min wall (build %s, checks %s, review %s, waiting %s), %s ticket(s), %s build(s), "
                     "%s review(s), %s catch(es), %s stop(s)" % (
                         name, rec.get("feature", "?"), tm.get("wall_minutes", "?"), phases.get("build", 0),
                         phases.get("checks", 0), phases.get("review", 0), phases.get("waiting", 0),
                         t.get("tickets", "?"), t.get("builds", "?"), t.get("reviews", "?"), t.get("catches", "?"),
                         len((rec.get("you") or {}).get("stops", []))))
    return "\n".join(lines) + "\n"
