"""The eval's counts of stories, quick checks, full runs skipped as unchanged and depth changes, from the run log."""

import re

RETIGHTEN = "re-tighten:"
_CHANGE = re.compile(r"^(\S+) (\S+)->(\S+) (.*)$")


def counts(events):
    """stories, full_runs_skipped, quick_checks, depth_retightens and level3_stories from an iterable of log events,
    each its name, or its name and detail (`DEPTH <story> <from>-><to> <reason>`); 0 for each one absent."""
    texts = list(events)
    names = [text.split(" ", 1)[0] for text in texts]
    found = [_CHANGE.match(text[len("DEPTH "):]) for text in texts if text.startswith("DEPTH ")]
    tightened = sum(1 for change in found if change and change.group(4).startswith(RETIGHTEN))
    return {"stories": names.count("STORY-DONE"), "full_runs_skipped": names.count("GATE-SKIP-UNCHANGED"),
            "quick_checks": names.count("GATE-QUICK"), "depth_retightens": tightened,
            "level3_stories": names.count("STORY-LEVEL3")}


def depth_changes(rows):
    """[{story, from, to, reason}] for each `DEPTH` row (time, ticket, event, detail) of the log, in log order."""
    out = []
    for _, _, event, detail in rows:
        found = _CHANGE.match(detail) if event == "DEPTH" else None
        if found:
            out.append(dict(zip(("story", "from", "to", "reason"), found.groups())))
    return out


def line(counts):
    """The summary line for counts (or a totals dict that holds them), or "" when all of them are 0."""
    changes = len(counts.get("depth_changes") or [])
    parts = []
    if any(counts.get(name, 0) for name in ("stories", "full_runs_skipped", "quick_checks")):
        parts.append("stories %d, quick checks %d, full runs skipped as unchanged %d" % (
            counts["stories"], counts["quick_checks"], counts["full_runs_skipped"]))
    if changes or counts.get("depth_retightens", 0) or counts.get("level3_stories", 0):
        parts.append("depth changes %d (re-tightened %d), stories with a level 3 ticket %d" % (
            changes, counts.get("depth_retightens", 0), counts.get("level3_stories", 0)))
    return "  " + ", ".join(parts) if parts else ""
