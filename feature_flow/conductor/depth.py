"""`depth <story> lighten|add|remove ...`: the orchestrator changes a story's review depth inside a safety floor.

The depth ladder is strict (a pair), light (one reviewer), lightest (one reviewer, diff only). A change is kept in
the run-state key `story_depth` (`<story>=<depth>` pairs); the planned depth (commands.md at HEAD) is never written.
"""

from feature_flow.conductor import stories
from feature_flow.conductor.errors import Stop

LADDER = ("strict", "light", "lightest")
BLOCKS = ("second-reviewer", "reviewer-commands")  # the two steps of the ladder
FLOOR = ("smoke", "quick-check", "floor-guard", "footprint", "full-test", "acceptance", "final-review")
KEY = "story_depth"
QUICK_CHECK = "gate"  # a failure source starting so is the quick check; footprint, Done when and batch failures are not
USAGE = ("usage: depth <story> lighten <reason...> | depth <story> add|remove %s <reason...> "
         "(the reason is one line of at least 2 characters)" % "|".join(BLOCKS))
LOCK = "FLOW_DEPTH_LOCK"


class Refused(Exception):
    """The `DEPTH-REFUSED` line printed with exit 1: a change the floor, the lock or the story's state refused."""


def _stored(c):
    return dict(pair.split("=", 1) for pair in c.all.get(KEY, "").split() if "=" in pair)


def planned(c, story):
    """The depth commands.md plans for the story ("" when it has no `Story <name>:` line), raised to strict for a
    story with a level 3 ticket (Story 1: such a story is reviewed at strict whatever commands.md says)."""
    plan = next((s.depth for s in stories.load(c) if s.name == story), "")
    return "strict" if plan in ("light", "lightest") and stories.level3(c, story) else plan


def current(c, story):
    """The depth in force: the one the orchestrator set (never lightest for a story with a level 3 ticket), else
    the planned one."""
    stored = _stored(c).get(story)
    if stored == "lightest" and stories.level3(c, story):
        return "light"
    return stored or planned(c, story)


def effective(c, story):
    """The depth the story's review runs at."""
    return current(c, story)


def floor(c, story, action, block, cur, new):
    """The name of the floor the change would break, or None."""
    if block in FLOOR:
        return block
    if cur == "none":
        return "final-review"
    if action != "add" and c.settings.depth_lock:
        return LOCK
    if new == "lightest" and stories.level3(c, story):
        return "level-3-story-light"
    return None


def _target(action, block, cur):
    """(the depth after the change, why it is no change or None)."""
    at = LADDER.index(cur)
    if action == "lighten":
        return (cur, "nothing to change") if at == 2 else (LADDER[at + 1], None)
    step = BLOCKS.index(block)  # step 0 is strict <-> light, step 1 is light <-> lightest
    if action == "remove":
        if at > step:
            return cur, "nothing to change"
        if at < step:
            return cur, "out of order: remove %s first" % BLOCKS[step - 1]
        return LADDER[at + 1], None
    if at <= step:
        return cur, "nothing to change"
    if at > step + 1:
        return cur, "out of order: add %s first" % BLOCKS[step + 1]
    return LADDER[at - 1], None


def _refuse(c, story, cur, new, what, reason):
    line = "DEPTH-REFUSED %s %s->%s %s: %s" % (story, cur, new, what, reason)
    c.log(line)
    raise Refused(line)


def run(c, args):
    """Change a story's depth. args: <story> lighten <reason...> | <story> add|remove <block> <reason...>."""
    words = list(args)
    if len(words) < 3 or words[1] not in ("lighten", "add", "remove"):
        raise Stop(USAGE)
    story, action = words[0], words[1]
    block = "" if action == "lighten" else words[2]
    reason = " ".join(words[2 if action == "lighten" else 3:])
    if story not in {s.name for s in stories.load(c)}:
        raise Stop("%s: unknown story %s" % (USAGE, story))
    if action != "lighten" and block not in BLOCKS + FLOOR:
        raise Stop("%s: unknown block %s" % (USAGE, block))
    if reason.startswith("re-tighten:"):
        raise Stop("%s: a reason may not start with re-tighten: (the conductor's own marker)" % USAGE)
    if len(reason) < 2 or not reason.isprintable() or len(reason) > 4096:
        raise Stop("%s: give a one-line reason of 2 to 4096 characters" % USAGE)
    cur = current(c, story)
    if cur not in LADDER + ("none",):
        raise Stop("story %s has no review depth in commands.md" % story)
    new, why = _target(action, block, cur) if cur in LADDER and block not in FLOOR else (cur, None)
    broken = floor(c, story, action, block, cur, new)
    if broken:
        _refuse(c, story, cur, new, "floor " + broken, reason)
    if (c.all.get("story_review", "").split() or [""])[0] == story or stories.complete(c, story):
        _refuse(c, story, cur, new, "no effect now", reason)
    if why:
        _refuse(c, story, cur, new, why, reason)
    found = _stored(c)
    found[story] = new
    c.all[KEY] = " ".join("%s=%s" % pair for pair in sorted(found.items()))
    c.save()
    line = "DEPTH %s %s->%s %s" % (story, cur, new, reason)
    c.log(line)
    return line


def retighten(c, story, source):
    """After a failure (source: quick check, full run, story review or acceptance) put the story back to its planned
    depth, logging it; nothing when it is at the planned depth already."""
    cur, plan = current(c, story), planned(c, story)
    if cur == plan or not plan:
        return None
    found = _stored(c)
    found[story] = plan
    c.all[KEY] = " ".join("%s=%s" % pair for pair in sorted(found.items()))
    c.save()
    c.log("DEPTH %s %s->%s re-tighten: %s" % (story, cur, plan, source))
    return plan


def retighten_ticket(c, path, source):
    """retighten the story of the ticket at path; nothing for a ticket outside a story."""
    story = stories.of(c, path) if stories.active(c) else None
    if story is not None:
        retighten(c, story.name, source)


def retighten_all(c, source):
    """retighten every story whose depth differs from its planned one."""
    for name in sorted(_stored(c)):
        retighten(c, name, source)
