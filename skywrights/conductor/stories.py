"""The conductor's view of a plan's stories (`Story: <name>` in a ticket, `Story <name>: <depth>` in commands.md,
read by skywrights.plan.stories): which story a ticket belongs to, which tickets one builder takes with it, when
a story is complete and due for its full run, and the settings a plan with stories refuses."""

import re

from skywrights.infra import git
from skywrights.plan import stories, tickets
from skywrights.conductor import storylevel
from skywrights.conductor.errors import Stop
from skywrights.conductor.settings import mode_ok


def _read(c):
    """(the ticket graph, the plan's stories), read from the plan folder and commands.md at HEAD."""
    graph = tickets.Graph(tickets.ticket_files(c.at(tickets.ticket_folder(c.plan)).as_posix()))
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


CHECKPOINT_FIRST = ("a second reviewer checks the round's Done when and scope at the same time: do the quality "
                    "review only (the guide's checks 2 and 3), and probe the combined diff as a hostile caller")
CHECKPOINT_SECOND = ("a second reviewer checks the code's quality at the same time: do the spec checks only (the "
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
    """True when the review under way is a pair: a strict story's, any story's or checkpoint's review when the run
    has two reviewers (careful), but never the review of the whole delivery at the end."""
    found = review(ws)
    if found:
        return found[1] == "strict" or ws.reviewers == 2
    return ws.reviewers == 2 and ws.all.get("checkpoint_mid") == "1"


def notes(ws, part=0):
    """The conductor's notes for the review of a story: its scope and depth. part 0 is the one (or the first)
    reviewer, 1 the second reviewer of a pair. [] outside a story review."""
    found = review(ws)
    if not found:
        return [CHECKPOINT_SECOND if part else CHECKPOINT_FIRST] if pair(ws) else []
    out = ["this is the review of story `%s`, not of the whole feature: only its tickets are in scope" % found[0]]
    out.append("When two API requirements conflict, start a numbered major or blocker finding with "
               "API-CONFLICT and name both behaviors. Require one regression exercising them together.")
    out += storylevel.checklist(storylevel.of_story(ws, _numbers(_conductor(ws), found[0])))
    if ws.all.get("compared." + found[0]):
        out.append("Verify the combined regression for the conflicting API requirements. "
                   "Fail the review if either behavior lacks evidence.")
    if found[1] == "lightest":
        out.append(LIGHTEST)
    if pair(ws):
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
        c.all.pop("story_round." + name, None)
        c.all.pop("story_lane." + name, None)
        c.save()
        c.log("STORY-DONE %s none" % name)
        return False
    from skywrights.conductor import depth as story_depth  # depth imports this module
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


def keep_for_end(ws, items):
    """In a "story" run, a story's (or a checkpoint's) reviewed tickets [(num, base)] stay on the `reviewed` list,
    so the review of the whole delivery at the end covers them from the oldest base. Not when one review already
    covered every ticket of the plan."""
    if getattr(ws, "review", "") != "story":
        return
    c = _conductor(ws)
    if len(items) >= len(tickets.ticket_files(c.at(tickets.ticket_folder(c.plan)).as_posix())):
        return
    nums = {num for num, _ in items}
    held = [i for i in ws.all.get("reviewed", "").split() if i.split(":")[0] not in nums]
    ws.all["reviewed"] = " ".join(held + ["%s:%s" % item for item in items])


def passed(ws):
    """The story's review passed: its tickets leave the deferred list, its review state is cleared."""
    keep_for_end(ws, review_items(ws))
    nums = {num for num, _ in review_items(ws)}
    ws.all.pop("story_review_base." + review(ws)[0], None)
    ws.all.pop("story_round." + review(ws)[0], None)
    ws.all.pop("story_lane." + review(ws)[0], None)
    ws.all.pop("review_failed." + review(ws)[0], None)
    ws.all.pop("compared." + review(ws)[0], None)
    ws.log("STORY-DONE %s %s" % review(ws))
    ws.all["deferred"] = " ".join(i for i in ws.all.get("deferred", "").split() if i.split(":")[0] not in nums)
    _leave(ws)
    ws.all.update({"checkpoint_round": "", "story_logged": ""})
    ws.save()


def failed(ws, findings):
    """The story's review failed: reopen the ticket the first blocker or major finding names, else the story's
    last ticket, with the findings. No fix ticket is written."""
    from skywrights.conductor import checkpoint  # checkpoint imports this module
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
    from skywrights.conductor import depth  # depth imports this module
    depth.retighten(c, name, "story review")
    # An explicit conflict finding is a request for advice, never authority to revise the plan.
    if (c.all.get("review_failed." + name) and not c.all.get("compared." + name)
            and re.search(r"(?mi)^\s*\d+\.\s+(?:major|blocker)\s+API-CONFLICT\b", findings)):
        c.all["comparison." + target] = name
    c.all["review_failed." + name] = "1"
    checkpoint.reopen(c, (target, base, checkpoint.ticket_path(c, target), None), "story review of %s" % name,
                      findings)
    _leave(ws)
    c.all["story_logged"] = ""
    c.save()
    c.log("STORY-FAIL %s" % name)


def stops(c):
    """Stories need the gate on and no relay."""
    if not c.gate_on and _read(c)[0].story:
        raise Stop("story claims require verification. Enable the gate before starting")
    mode_ok("stories_relay", stories=active(c), relay=c.relay)
