"""The eval's counts of stories, quick checks and full runs skipped as unchanged, from the run log's events."""


def counts(events):
    """stories, full_runs_skipped and quick_checks from an iterable of log event names; 0 for each one absent."""
    names = list(events)
    return {"stories": names.count("STORY-DONE"), "full_runs_skipped": names.count("GATE-SKIP-UNCHANGED"),
            "quick_checks": names.count("GATE-QUICK")}


def line(counts):
    """The summary line for counts (or a totals dict that holds them), or "" when all three are 0."""
    if not any(counts.get(name, 0) for name in ("stories", "full_runs_skipped", "quick_checks")):
        return ""
    return "  stories %d, quick checks %d, full runs skipped as unchanged %d" % (
        counts["stories"], counts["quick_checks"], counts["full_runs_skipped"])
