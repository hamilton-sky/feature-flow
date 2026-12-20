"""A plan's stories: the tickets that share a `Story: <name>` header line, and the checks on that grouping."""

import re
from dataclasses import dataclass

from feature_flow.plan import tickets

DEPTHS = ("strict", "light", "lightest", "none")


@dataclass(frozen=True)
class Story:
    name: str
    depth: str
    numbers: list


def read(graph, commands_text):
    """The plan's stories in order of their first ticket: Story(name, depth, numbers), depth "" when the
    commands text has no `Story <name>:` line."""
    numbers = {}
    for t in graph.order:
        if t in graph.story:
            numbers.setdefault(graph.story[t], []).append(t)
    return [Story(name, tickets.commands_text_value(commands_text, "Story " + name), nums)
            for name, nums in numbers.items()]


def grouping_problem(folder, graph=None):
    """Require a deliberate grouping choice for newly drafted multi-ticket plans."""
    if graph is None:
        graph = tickets.Graph(tickets.ticket_files(tickets.ticket_folder(folder)))
    if len(graph.order) < 2:
        return ""
    spec = folder / "spec.md"
    text = spec.read_text(encoding="utf-8") if spec.is_file() else ""
    lines = [line for line in text.splitlines() if line.startswith("Grouping:")]
    expected = "stories" if graph.story else "tickets"
    if len(lines) != 1 or not re.fullmatch(r"Grouping:\s+" + expected + r"[,.:;—–-]?\s+(?=.*\w)\S.*", lines[0]):
        return "Add one line to spec.md explaining the grouping choice: Grouping: %s <reason>" % expected
    return ""


def problems(graph, commands_text, *, shared=False):
    """One error line per problem in the grouping; none for a plan without `Story:` or `Story <name>:` lines."""
    found = read(graph, commands_text)
    named = [] if shared else re.findall(r"^Story ([^\s:]+):", commands_text, flags=re.M)
    if not found and not named:
        return []
    errors = []
    for s in found:
        if not re.match(r"^[a-z0-9-]+$", s.name):
            errors.append('%s: Story name "%s" must be lower case letters, digits and hyphens'
                          % (graph.lab[s.numbers[0]], s.name))
    for s in found:
        if not s.depth:
            errors += ['%s: Story %s has no depth. add "Story %s: strict|light|lightest|none" to commands.md'
                       % (graph.lab[t], s.name, s.name) for t in s.numbers]
        elif s.depth not in DEPTHS:
            errors.append('%s: Story %s depth "%s" must be strict, light, lightest or none'
                          % (graph.lab[s.numbers[0]], s.name, s.depth))
    for s in found:
        if len(s.numbers) < 2:
            errors.append("commands.md: Story %s has %d ticket, group at least two related tickets" % (s.name, len(s.numbers)))
    have = {s.name for s in found}
    errors += ["commands.md: Story %s names no ticket" % n for n in dict.fromkeys(named) if n not in have]
    for s in found:
        if s.numbers[-1] - s.numbers[0] + 1 != len(s.numbers):
            errors.append("%s: Story %s tickets are not numbered one after another" % (graph.lab[s.numbers[0]], s.name))
    for s in found:
        for t in s.numbers:
            errors += ["%s: Story %s ticket is blocked by %d, numbered after it" % (graph.lab[t], s.name, m)
                       for m in graph.blk[t] if m > t]
    if found:
        if re.search(r"^Gate:", commands_text, flags=re.M):
            errors.append("commands.md: a plan with stories sets its own gate. remove the Gate: line")
        mode = tickets.commands_text_value(commands_text, "Mode").split(" ")[0].lower()
        if mode in ("careful", "fix"):
            errors.append("commands.md: stories need Mode: feature or small, not %s" % mode)
    return errors
