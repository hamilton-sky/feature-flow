"""The conductor's view of a plan's stories (`Story: <name>` in a ticket, `Story <name>: <depth>` in commands.md,
read by feature_flow.plan.stories): which story a ticket belongs to, which tickets one builder takes with it, when
a story is complete and due for its full run, and the settings a plan with stories refuses."""

import os

from feature_flow.infra import git
from feature_flow.plan import stories, tickets
from feature_flow.conductor.errors import Stop
from feature_flow.conductor.settings import mode_ok


def _read(c):
    """(the ticket graph, the plan's stories), read from the plan folder and commands.md at HEAD."""
    graph = tickets.Graph(tickets.ticket_files(c.at(c.plan / (os.environ.get("FLOW_TICKETS") or "tasks"))))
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


def due_story(c):
    """The first story, by its first ticket, that is complete and has a ticket among the deferred ones; or None."""
    deferred = {num for num, _ in c.deferred()}
    for s in load(c):
        if complete(c, s.name) and deferred & {tickets.number(p) for p in members(c, s.name)}:
            return s
    return None


def rest(c, first, level_of, alone):
    """(the story of first, the paths of the open tickets one builder takes after first, in number order). None
    and [] when first is in no story, is in alone or is level 3. A ticket is left out when it is in alone, is level
    3 (level_of(path)), or is blocked by an unresolved ticket that is neither first nor already taken."""
    graph, found = _read(c)
    num = int(tickets.number(first))
    story = next((s for s in found if num in s.numbers), None)
    if story is None or graph.lab[num] in alone or level_of(first) >= 3:
        return story, []
    taken = [num]
    for n in story.numbers:
        path = graph.path[n]
        if (n <= num or tickets.status(path) != "open" or graph.lab[n] in alone or level_of(path) >= 3
                or any(b not in taken and tickets.status(graph.path[b]) not in tickets.DONE for b in graph.blk[n])):
            continue
        taken.append(n)
    return story, [graph.path[n] for n in taken[1:]]


def oldest_base(items):
    """The commit a review of the deferred items [(num, base)] starts from: their oldest base."""
    bases = sorted({base for _, base in items})
    if len(bases) == 1:
        return bases[0]
    result = git._git("merge-base", "--octopus", *bases, check=False)
    if result.returncode != 0 or not result.stdout.strip():
        raise Stop("cannot find where the story's tickets started: %s" % result.stderr.strip())
    return result.stdout.strip()


def stops(c, lanes):
    """Stop when a plan with stories runs with lanes or with FLOW_RELAY: a story is one build, and neither can
    take it."""
    found = active(c)
    mode_ok("stories_lanes", stories=found, lanes=lanes)
    mode_ok("stories_relay", stories=found, relay=c.relay)
