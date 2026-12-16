"""The level steps of a Workspace, as functions taking it: the level known from the ticket at base, whether the
ticket allows editing the flow's own code, and the level raised from the built diff."""

from pathlib import Path

from feature_flow.infra import git
from feature_flow.plan import tickets
from feature_flow.verify import floorguard
from feature_flow.conductor.policy import levels
from feature_flow.conductor.revisions import changed_files


def flow_edit_allowed(w):
    try:
        source = git._git("show", "%s:%s" % (w.plan_rev(), Path(w.ticket()).as_posix()), check=False,
                          cwd=w.folder)
    except OSError:
        return False
    if source.returncode != 0:
        return False
    return "flow-edit" in floorguard.allow_line(source.stdout).split()


def base_level(w):
    """The level known before the build, from the ticket at base: its `Level:` line, raised to 3 by
    `Review: full` or `Type: convert`. 0 when none of these is there."""
    level, why = levels.declared(w.ticket_at_base())
    w.st["level_note"] = levels.describe(level, why) if level else ""
    return level


def measure_level(w):
    """Raise the ticket's level from the built diff, never lower it: a path on commands.md's `Sensitive:` line
    makes it 3, and a level 1 diff over the small limits makes it 2."""
    level = w.num("level")
    hit = []
    patterns = tickets.sensitive_patterns(w.commands_at_base())
    if patterns and level < 3:
        hit = [p for p in changed_files(w, w.get("base"))
               if tickets.matches_sensitive(p, patterns)]
    files, lines, binary = 0, 0, False
    if level == 1 and not hit:  # the size only matters to a level 1 diff that no Sensitive path raised
        files, lines, binary = git.diff_size(w.get("base"), "HEAD", w.plan.as_posix(), cwd=w.folder)
    level, why = levels.measured(level, hit, files, lines, binary, w.small_files, w.small_lines)
    if why:
        w.st["level_note"] = levels.describe(level, why)
    w.st["level"] = level
    if level:
        w.log("LEVEL-%d" % level)
    return level
