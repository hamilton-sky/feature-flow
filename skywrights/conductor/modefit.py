"""Mode fit: which mode a drafted plan calls for, judged from the plan's own facts, never from the words of the ask.

The session guesses a mode from the user's words before the plan exists. Once the planner has drafted it, the
plan says more: how many tickets, which are level 3, and which reach a `Sensitive:` path. `fit` compares the
mode on the draft's `Mode:` line with what those facts call for, and says one of:

- `ok`: the mode fits.
- `raise`: the plan is heavier than its mode (a `small` or `fix` plan with a level 3 ticket, or more tickets than a
  small run batches). A stricter mode may be taken without asking, like any stricter change to a flow.
- `lighter`: the plan is lighter than its mode (a `feature` plan of a few level 1-2 tickets that reach no
  Sensitive path). Only the user's yes takes a lighter mode.

A plan's level 3 tickets keep their own reviews in every mode, so `careful` is never suggested by itself: it
stays the user's word for risky work. `set` rewrites the draft's `Mode:` line; it never touches an accepted plan.
"""

import os
import re
from pathlib import Path

from skywrights.conductor import footprint
from skywrights.conductor.policy import levels
from skywrights.infra import plan_approval
from skywrights.plan import commands as plan_commands, draft_edit, modes, tickets

SMALL_MAX = 5  # a small run builds batches of up to 5 small tickets
LIGHTER_MAX = 3  # a feature plan this small, with nothing risky, is cheaper as small
WEIGHT = {"fix": 1, "small": 1, "feature": 2, "explore": 2, "careful": 3}
MODE_LINE = re.compile(r"^Mode:.*$", re.MULTILINE)


class Facts:
    def __init__(self, count, level3, unknown):
        self.count = count  # tickets in the plan
        self.level3 = level3  # [(NN, why)] of the tickets that are level 3 before any build
        self.unknown = unknown  # [NN] of the tickets with no Touches: line


def facts(folder):
    """What the plan in folder (a draft or an accepted plan) says about its own size and risk."""
    folder = Path(folder)
    commands = plan_commands.resolve(folder)
    text = commands.read_text(encoding="utf-8") if commands.is_file() else ""
    sensitive = tickets.sensitive_patterns(text)
    level3, unknown, paths = [], [], tickets.ticket_files(tickets.ticket_folder(folder))
    for path in paths:
        body = Path(path).read_text(encoding="utf-8")
        num = tickets.number(path)
        level, why = levels.declared(body)
        touches = footprint.touches(body)
        if touches is None:
            unknown.append(num)
        hits = [p for p in (touches or []) if not footprint.disjoint([p], sensitive)] if sensitive else []
        if level >= 3:
            level3.append((num, why or "it says Level: 3"))
        elif hits:
            level3.append((num, "it touches the Sensitive path %s" % hits[0]))
    return Facts(len(paths), level3, unknown)


def plan_mode(folder):
    """The mode on the plan's `Mode:` line (an old `Profile:` line is read too), "" for none."""
    commands = plan_commands.resolve(folder)
    if not commands.is_file():
        return ""
    text = commands.read_text(encoding="utf-8")
    try:
        return modes.resolve({}, plan_commands.mode(folder),
                             tickets.commands_text_value(text, "Profile"))[0]
    except modes.UnknownProfile:
        return ""


def fit(folder):
    """(verdict, mode, reason): verdict is ok, raise or lighter; mode is the one the facts call for."""
    mode = plan_mode(folder) or "feature"
    f = facts(folder)
    tag = lambda pairs: ", ".join("%s (%s)" % pair for pair in pairs[:3])
    if WEIGHT[mode] == 1:
        if f.level3:
            return "raise", "feature", "ticket(s) %s are level 3, which a %s run can't batch" % (tag(f.level3), mode)
        if mode == "small" and f.count > SMALL_MAX:
            return ("raise", "feature", "%d tickets is more than a small run batches (%d)"
                    % (f.count, SMALL_MAX))
        if mode == "fix" and f.count > 1:
            return "raise", "feature", "a fix is one ticket, this plan has %d" % f.count
        return "ok", mode, "%d ticket(s), none level 3" % f.count
    if mode in ("feature", "explore") and not f.level3 and not f.unknown and f.count <= LIGHTER_MAX:
        return ("lighter", "small", "%d ticket(s), none level 3 and none on a Sensitive path: one review at the end "
                "and one full suite would do" % f.count)
    if f.level3:
        return "ok", mode, "%d of %d ticket(s) are level 3: %s" % (len(f.level3), f.count, tag(f.level3))
    return "ok", mode, "%d ticket(s), none level 3" % f.count


def line(folder):
    """The `MODE-FIT` line the session acts on, and the log records."""
    verdict, mode, reason = fit(folder)
    if verdict == "raise":
        return "MODE-FIT raise %s: %s. a stricter mode needs no yes: run mode-fit set %s" % (mode, reason, mode)
    if verdict == "lighter":
        return ("MODE-FIT lighter %s: %s. offer it with the plan; only the user's yes takes it (mode-fit set %s)"
                % (mode, reason, mode))
    extra = ""
    commands = plan_commands.resolve(folder)
    if mode == "small" and commands.is_file() and tickets.commands_text_value(
            commands.read_text(encoding="utf-8"), "Acceptance"):
        extra = (". note: its Acceptance: line starts a tester before the build, which a small plan leaves out: "
                 "drop the line and let the last ticket's check block run the bar")
    return "MODE-FIT ok %s: %s%s" % (mode, reason, extra)


def set_mode(folder, mode):
    """Write `Mode: <mode>` into the draft, replacing its Mode: line or adding one at the end."""
    if mode not in modes.MODES:
        raise ValueError("the mode must be %s, not %s" % (", ".join(modes.ORDER), mode))
    before = plan_approval.digest(Path(folder), Path(folder).name) if draft_edit.locate(folder) else None
    commands = plan_commands.resolve(folder)
    if commands != Path(folder) / "commands.md":
        commands = Path(folder) / "spec.md"
    if not commands.is_file():
        raise ValueError("no draft plan with a commands.md in %s" % Path(folder).as_posix())
    text = commands.read_text(encoding="utf-8")
    new = "Mode: `%s`" % mode
    text = MODE_LINE.sub(new, text, count=1) if MODE_LINE.search(text) else text.rstrip("\n") + "\n" + new + "\n"
    draft_edit.commit(folder, {commands: text.replace("\n", os.linesep).encode("utf-8")}, expected=before)
    return "OK Mode: %s in %s" % (mode, commands.as_posix())
