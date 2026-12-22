"""What happens after a build's checks pass and after a review fails. Pure: the caller reads the state and the
ticket, then saves, logs and hands out what these return."""

from __future__ import annotations

import re

FINDING = re.compile(r"^[ \t]*(?:[0-9]+\.[ \t]+\[?|[-*][ \t]+\[)(blocker|major|minor)\b", re.IGNORECASE)
FULL_ROUNDS = 2  # a level 2 ticket's rounds in which a major finding still sends it back


_UNMET = re.compile(r"\bNOT MET\b", re.I)
ADVISORY_OWNER = re.compile(r"^\s*-\s*Acceptance(?: run)?:\s+.*\bNOT MET for ticket (\d{1,8}), "
                       r"not for this ticket\.?\s*$", re.I)
_SCOPE_CONFLICT = re.compile(r"\b(?:outside|out[- ]of[- ]scope|violation|unauthori[sz]ed|unexpected|"
                             r"not (?:allowed|ok|listed|approved|in scope)|unrelated|fail(?:ed)?|exceeds?|but|however)\b", re.I)


def unmet(line, *, pending=()):
    """Only a clearly attributed advisory result may belong to an open dependent."""
    scope = re.match(r"^\s*-\s*scope:\s*(.*)$", line, re.I)
    if scope:
        value = scope[1].strip()
        if not re.fullmatch(r"OK(?:\.(?:\s+.+)?)?", value, re.I) or _SCOPE_CONFLICT.search(value):
            return True
    if re.match(r"^\s*-\s*test first:\s*MISSING", line, re.I):
        return True
    if not _UNMET.search(line):
        return False
    other = ADVISORY_OWNER.fullmatch(line)
    return not (other and other[1] in pending and len(_UNMET.findall(line)) == 1)


def followups_only(findings):
    """True when a FAIL reply's only reasons are major or minor findings: no blocker, no NOT MET bullet,
    no missing test first and no scope problem. Such a level 2 ticket may pass with follow-ups."""
    severities = []
    for line in findings.splitlines():
        match = FINDING.match(line)
        if match:
            severities.append(match.group(1).lower())
        if unmet(line):
            return False
    return bool(severities) and "blocker" not in severities


def may_defer_findings(level, round_no, review_pass):
    """The same threshold drives both the review instructions and verdict handling."""
    if review_pass == "pair":
        return level in (1, 2)
    return level == 2 and round_no >= FULL_ROUNDS


def after_checks(cadence, level, fast, gate_on, checks_ran, small_note, round_no, level_note, pair=False, managed=False):
    """(decision, review_pass, notes, events) for a build whose checks passed. The mode's review cadence decides:
    only "ticket" (a private test switch, no mode sets it) reviews a ticket now; "story" and "end" defer it to its story's review or to the review
    of the whole delivery. With the gate off nothing but the review checks a ticket, so it is reviewed now whatever
    the cadence says. A budget's fast mode also defers a ticket below level 3 in a "ticket" run. notes are the
    reviewer notes to add after the checks' own, in order; events the log events (REVIEW-SMALL, REVIEW-SINGLE,
    REVIEW-PAIR). With pair, one review becomes two reviewers side by side: quality, and the ticket's spec checklist."""
    if gate_on and (cadence != "ticket" or (fast and level < 3)):
        return "defer", "", [], []
    notes = []
    if level:
        notes.append(level_note)
    if pair:
        review_pass, events = "pair", ["REVIEW-PAIR"]
    elif level == 0 and gate_on and checks_ran and small_note:
        review_pass, events = "single", ["REVIEW-SMALL"]
        notes.append(small_note)
    else:
        review_pass, events = "single", ["REVIEW-SINGLE"]
        notes.append("one review covers the spec and quality passes: do the spec checklist first" +
                     (", then probe the change as a hostile caller, as the guide says for level 3"
                      if level == 3 else ""))
    if managed:
        notes.append("This delivery requires rework for every major, blocker or unmet checklist item.")
        return "review", review_pass, notes, events
    if not may_defer_findings(level, round_no, review_pass):
        return "review", review_pass, notes, events
    if review_pass == "pair":
        notes.append("from the first round, only a blocker or a NOT MET bullet sends the ticket back: majors "
                     "and minors go to the plan's followups.md and the ticket passes")
    else:
        notes.append("this is round %d: from now on only a blocker finding sends the ticket back. majors and "
                     "minors go to the plan's followups.md and the ticket passes" % (round_no + 1))
    return "review", review_pass, notes, events


def on_fail(level, round_no, review_pass, findings):
    """Defer eligible findings only when the checklist, scope and required proof are complete."""
    if may_defer_findings(level, round_no, review_pass) and followups_only(findings):
        return "followups"
    return "send_back"
