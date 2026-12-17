"""Two independent reply files per paired review, bound to its revision and attempt."""

import re
import secrets
from pathlib import Path

from feature_flow.conductor import contract
from feature_flow.conductor.errors import Stop
from feature_flow.infra import git


def assign(ws):
    ws.st["review_jobs"] = " ".join((ws.get("review_sha"), secrets.token_hex(12), secrets.token_hex(12)))
    ws.st["verdict"] = ""


def paths(ws):
    """The same two paths survive a prompt reprint. A new handout always has new job IDs."""
    record = (ws.get("review_jobs") or "").split()
    if (len(record) != 3 or record[0] != ws.get("review_sha") or record[1] == record[2]
            or not all(re.fullmatch("[0-9a-f]{24}", job) for job in record[1:])):
        return []
    return [ws.state_file.with_name("prompt-%s-%s.reply" % (ws.feature, job)) for job in record[1:]]


def read(ws, submitted):
    """The first assigned filename submits the pair. Neither reply can supply the other job."""
    jobs = paths(ws)
    if ws.get("verdict"):
        raise Stop("a verdict was already recorded for this pair. Run next")
    if not jobs or Path(submitted).resolve() != jobs[0].resolve() or git.head(cwd=ws.folder) != ws.get("review_sha"):
        return [], "missing or stale review assignment"
    try:
        if any(path.is_symlink() or not path.is_file() for path in jobs) or jobs[0].samefile(jobs[1]):
            return [], "save a separate reply for each assigned review job"
        parts = [path.read_text(encoding="utf-8") for path in jobs]
    except (OSError, UnicodeError):
        return [], "cannot read both review replies"
    for part in parts:
        problem = contract.review_problem(part)
        if problem:
            return parts, problem  # inspect engineering stops even when a verdict is missing
    return parts, ""
