"""Find mandatory ticket proof that reviewers cannot read."""

import os
import re
from pathlib import Path

from feature_flow.plan import tickets

CORRECTION = ("Make Done when cite an independently runnable approved check or a review-visible, "
              "revision-bound result. Keep Answer for handoff notes.")

_HEADING = re.compile(r"^#{1,6}\s+")
_FENCE = re.compile(r"^(`{3,}|~{3,})")
_ANSWER = r"(?:`+)?(?:##\s+)?(?:the\s+)?Answer\b(?:`+)?"
_HIDDEN_PROOF = re.compile(
    rf"^(?:The\s+)?{_ANSWER}\s+(?:(?:must|shall)\s+)?"
    r"(?:contain(?:s)?|document(?:s)?|include(?:s)?|record(?:s)?|show(?:s)?|list(?:s)?|provide(?:s)?)\b"
    rf"|^(?:Record|Put|Save|Capture|Document|Paste|Include|List)\b.*\b(?:in|into|under|to)\s+{_ANSWER}"
    r"|\b(?:evidence|proof|results?|output|exit codes?|logs?|transcript)\s+"
    r"(?:is\s+|(?:(?:is|must be|shall be)\s+)?(?:recorded|captured|shown|included|pasted|listed|documented|available)\s+)"
    rf"(?:only\s+)?in\s+{_ANSWER}",
    re.IGNORECASE,
)
_ALTERNATIVE = re.compile(r"\s+or\s+(?:an?\s+)?(?:approved|tracked|committed|review-visible|rerun|run)\b",
                          re.IGNORECASE)


def ticket_issues(path, lines):
    """Report explicit Answer requirements within the Done when section."""
    issues = []
    done = False
    fence = ""
    for number, line in enumerate(lines, 1):
        line = line.strip()
        marker = _FENCE.match(line)
        if fence:
            if re.fullmatch(re.escape(fence[0]) + "{%d,}" % len(fence), line):
                fence = ""
            continue
        if marker:
            fence = marker.group(1)
            continue
        if re.match(r"^##\s+Answer\b", line, re.IGNORECASE):
            break
        if _HEADING.match(line):
            done = bool(re.fullmatch(r"##\s+Done when\s*#*", line, re.IGNORECASE))
        elif done:
            criterion = re.sub(r"^(?:[-*+]|\d+[.)])\s+", "", line)
            if _HIDDEN_PROOF.search(criterion) and not _ALTERNATIVE.search(criterion):
                issues.append(dict(code="answer_only_proof", ticket=str(path), line=number,
                                   message="Done when requires evidence in Answer, which reviewers cannot read.",
                                   correction=CORRECTION))
    return issues


def plan_issues(plan):
    """Check the selected ticket layout before admitting a plan."""
    folder = tickets.ticket_folder(plan)
    if not folder.is_dir():
        return []
    return [issue for path in tickets.ticket_files(folder)
            for issue in ticket_issues(Path(os.path.relpath(path, plan)).as_posix(), tickets.records(path))]


def describe(issue):
    return "{ticket}:{line}: {message} {correction}".format(**issue)
