"""The conductor's view of a plan's stories (`Story: <name>` in a ticket, `Story <name>: <depth>` in commands.md,
read by feature_flow.plan.stories): which story a ticket belongs to, which tickets one builder takes with it, when
a story is complete and due for its full run, and the settings a plan with stories refuses."""

import os
import re

from feature_flow.infra import git
from feature_flow.plan import stories, tickets
from feature_flow.conductor import storylevel
from feature_flow.conductor.errors import Stop
from feature_flow.conductor.settings import mode_ok


def _read(c):
    """(the ticket graph, the plan's stories), read from the plan folder and commands.md at HEAD."""
    graph = tickets.Graph(tickets.ticket_files(c.at(c.plan / (os.environ.get("FLOW_TICKETS") or "tasks")).as_posix()))
    return graph, stories.read(graph, c.show_head(c.commands))


def load(c):
    """The plan's stories, in order of their first ticket."""
    return _read(c)[1]


def active(c):
    """True when the gate is on and at least one ticket of the plan has a `Story:` line."""
    return bool(c.gate_on) and bool(_read(c)[0].story)


def of(c, path):
    """The story the ticket at path belongs to, or None."""
    num = int(tickets.number(path))
    return next((s for s in load(c) if num in s.numbers), None)


def members(c, name):
    """The ticket paths of the story called name, in order."""
    graph, found = _read(c)
    return [graph.path[n] for s in found if s.name == name for n in s.numbers]


def complete(c, name):
    """True when every ticket of the story called name is resolved."""
    paths = members(c, name)
    return bool(paths) and all(tickets.status(p) in tickets.DONE for p in paths)


def handoffs(c, name):
    """[(number, text)] for each resolved ticket of the story called name, in number order: the last `Handoff:`
    line of its `## Answer`, or `no handoff note`."""
    out = []
    for path in members(c, name):
        if tickets.status(path) not in tickets.DONE:
            continue
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
        answer = text.split("\n## Answer", 1)[1] if "\n## Answer" in text else ""
        found = re.findall(r"^Handoff:[ \t]*(.*\S)[ \t]*$", answer, re.MULTILINE)
        out.append((tickets.number(path), found[-1] if found else "no handoff note"))
    return out


def handoff_text(c, name):
    """The paragraph that gives a story's builder the note each resolved ticket left, or "" when none is resolved."""
    found = handoffs(c, name)
    if not found:
        return ""
    return "\n".join(["Story `%s`." % name, "Resolved tickets of this story, with the note each left:"]
                     + ["- %s: %s" % (num, text if text == "no handoff note" else "Handoff: " + text)
                        for num, text in found])


def due_story(c):
    """The first story, by its first ticket, that is complete, not closed (its review was `none`) and has a ticket
    among the deferred ones; or None."""
    deferred = {num for num, _ in c.deferred()}
    for s in load(c):
        if s.name not in c.all.get("stories_closed", "").split() and complete(c, s.name) and deferred & {tickets.number(p) for p in members(c, s.name)}:
            return s
    return None


def rest(c, first, alone):
    """(the story of first, the paths of the open tickets one builder takes after first, in number order). None
    and [] when first is in no story or is in alone. A ticket is left out when it is in alone, or is blocked by an
    unresolved ticket that is neither first nor already taken."""
    graph, found = _read(c)
    num = int(tickets.number(first))
    story = next((s for s in found if num in s.numbers), None)
    if story is None or graph.lab[num] in alone:
        return story, []
    taken = [num]
    for n in story.numbers:
        path = graph.path[n]
        if (n <= num or tickets.status(path) != "open" or graph.lab[n] in alone
                or any(b not in taken and tickets.status(graph.path[b]) not in tickets.DONE for b in graph.blk[n])):
            continue
        taken.append(n)
    return story, [graph.path[n] for n in taken[1:]]


def reopen_after(c, path, source):
    """With the ticket at path reopened because of source: reopen every later resolved ticket of its story, each with
    a `Rebuild` note, and return their paths in number order ([] outside a story). The caller commits them."""
    story = of(c, path) if active(c) else None
    if story is None:
        return []
    num = tickets.number(path)
    later = [p for p in members(c, story.name) if int(tickets.number(p)) > int(num) and tickets.status(p) in tickets.DONE]
    for other in later:
        tickets.append_section(other, "Rebuild", "ticket %s failed (%s); this ticket was built on it and is built "
                               "again" % (num, source))
        tickets.set_open(other)
    return later


def oldest_base(items):
    """The commit a review of the deferred items [(num, base)] starts from: their oldest base."""
    bases = sorted({base for _, base in items})
    if len(bases) == 1:
        return bases[0]
    result = git._git("merge-base", "--octopus", *bases, check=False)
    if result.returncode != 0 or not result.stdout.strip():
        raise Stop("cannot find where the story's tickets started: %s" % result.stderr.strip())
    return result.stdout.strip()


LIGHTEST = ("this is a diff-only review of a story, run no command: not the Done when commands and not the Test "
            "command, the conductor already ran them. read the diff")
FIRST = ("a second reviewer checks the story's Done when and scope at the same time: do the quality review only "
         "(the guide's checks 2 and 3), and probe the combined diff as a hostile caller")
SECOND_NOTE = ("a second reviewer checks the code's quality at the same time: do the spec checks only (the "
               "guide's checks 1 and 4)")


def _conductor(ws):
    return getattr(ws, "c", ws)


def review(ws):
    """(name, depth) of the story whose review is under way, or None."""
    found = ws.all.get("story_review", "").split()
    return (found[0], found[1]) if len(found) == 2 else None


def review_items(ws):
    """[(num, base)] the feature review covers: the deferred tickets of the story under review, else all of them."""
    found = review(ws)
    if not found:
        return ws.deferred()
    nums = {tickets.number(p) for p in members(_conductor(ws), found[0])}
    return [item for item in ws.deferred() if item[0] in nums]


def _numbers(c, name):
    return {tickets.number(p) for p in members(c, name)}


numbers = _numbers


def level3(c, name):
    """The numbers of the story's tickets that are level 3: judged so, or declared `Level: 3`."""
    graph, found = _read(c)
    declared = {"%02d" % n for s in found if s.name == name for n in s.numbers if graph.level.get(n) == "3"}
    return sorted(declared | set(storylevel.of_story(c, _numbers(c, name))))


def pair(ws):
    """True when the review under way is a strict story's pair."""
    return (review(ws) or ("", ""))[1] == "strict"


def notes(ws, part=0):
    """The conductor's notes for the review of a story: its scope and depth. part 0 is the one (or the first)
    reviewer, 1 the second reviewer of a pair. [] outside a story review."""
    found = review(ws)
    if not found:
        return []
    out = ["this is the review of story `%s`, not of the whole feature: only its tickets are in scope" % found[0]]
    out += storylevel.checklist(storylevel.of_story(ws, _numbers(_conductor(ws), found[0])))
    if found[1] == "lightest":
        out.append(LIGHTEST)
    if found[1] == "strict":
        out.append(SECOND_NOTE if part else FIRST)
    return out


def begin_review(c):
    """After a story's checkpoint passed: True when its review is handed out next (story_review is set), False
    for a `none` story (STORY-DONE logged, the story closed, its tickets stay deferred for the final review)."""
    name = c.all.get("checkpoint_story", "")
    found = next((s for s in load(c) if s.name == name), None)
    if not name or found is None:
        return True
    if found.depth == "none":
        c.all["stories_closed"] = " ".join(c.all.get("stories_closed", "").split() + [name])
        c.all.update({"checkpoint_round": "", "checkpoint_story": ""})
        c.save()
        c.log("STORY-DONE %s none" % name)
        return False
    from feature_flow.conductor import depth as story_depth  # depth imports this module
    depth = story_depth.effective(c, name)
    level3 = storylevel.of_story(c, _numbers(c, name))
    if level3:
        c.log("STORY-LEVEL3 %s %s" % (name, " ".join(level3)))
    c.all["story_review"] = "%s %s" % (name, depth)
    c.save()
    return True


def _leave(ws):
    ws.all.update({"phase": "", "story_review": "", "checkpoint_story": "", "final_base": "", "review_attempt": "",
                   "review_sha": "", "scout_key": "", "checkpoint_sha": "", "verdict": ""})


def passed(ws):
    """The story's review passed: its tickets leave the deferred list, its review state is cleared."""
    nums = {num for num, _ in review_items(ws)}
    ws.log("STORY-DONE %s %s" % review(ws))
    ws.all["deferred"] = " ".join(i for i in ws.all.get("deferred", "").split() if i.split(":")[0] not in nums)
    _leave(ws)
    ws.all.update({"checkpoint_round": "", "story_logged": ""})
    ws.save()


def failed(ws, findings):
    """The story's review failed: reopen the ticket the first blocker or major finding names, else the story's
    last ticket, with the findings. No fix ticket is written."""
    from feature_flow.conductor import checkpoint  # checkpoint imports this module
    c = _conductor(ws)
    name = review(ws)[0]
    paths = members(c, name)
    nums = {int(tickets.number(p)): tickets.number(p) for p in paths}
    target = tickets.number(paths[-1])
    for line in findings.splitlines():
        found = re.match(r"^[ \t]*[0-9]+\.[ \t]+(blocker|major)\b.*\(ticket[ \t]+0*([0-9]+)\)", line, re.I)
        if found and int(found.group(2)) in nums:
            target = nums[int(found.group(2))]
            break
    base = dict(c.deferred()).get(target, git.head())
    from feature_flow.conductor import depth  # depth imports this module
    depth.retighten(c, name, "story review")
    checkpoint.reopen(c, (target, base, checkpoint.ticket_path(c, target), None), "story review of %s" % name,
                      findings)
    _leave(ws)
    c.all["story_logged"] = ""
    c.save()
    c.log("STORY-FAIL %s" % name)


def stops(c, lanes):
    """Stop when a plan with stories runs with lanes or with FLOW_RELAY: a story is one build, and neither can
    take it."""
    found = active(c)
    mode_ok("stories_lanes", stories=found, lanes=lanes)
    mode_ok("stories_relay", stories=found, relay=c.relay)
