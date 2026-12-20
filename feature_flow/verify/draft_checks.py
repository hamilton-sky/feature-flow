"""Read-only checks before plan review. Browser-specific conventions require explicit opt-in."""

from pathlib import Path
import re

from feature_flow.plan import commands, lint, tickets
from feature_flow.verify import proof


def _issue(code, message, correction):
    return dict(code=code, message=message, correction=correction)


def _browser_checks(draft, doc, bodies, checks):
    last = max(bodies)
    covered = {check.command for check in checks[last] if check.exit == 0 and not check.needs}
    missing = [key for key in ("Build", "Test") if doc.value(key) and doc.value(key).strip() not in covered]
    if missing:
        yield _issue("final_gate_coverage", "Ticket %02d lacks required %s checks." % (last, " and ".join(missing)),
                     "Put each missing commands.md command verbatim in the final Done when check block. "
                     "Require exit 0 and leave Acceptance to the conductor.")
    acceptance = doc.value("Acceptance").strip()
    if acceptance and (any(c.command == acceptance for group in checks.values() for c in group)
                       or any(proof.acceptance_line(body) == acceptance for body in bodies.values())):
        yield _issue("tester_owned_acceptance", "A ticket runs the tester-owned Acceptance command.",
                     "Keep Acceptance separate from ticket checks. The conductor runs it after implementation.")
    spec = commands.optional(draft / "spec.md").text.lower()
    if _live_count(spec):
        yield _issue("uncontrolled_clock", "The spec fixes a filtered count on a live time-dependent query.",
                     "Remove the fixed filtered count or state the controlled clock or routed fixture on that line.")
    waits = [str(n).zfill(2) for n, body in bodies.items() if _unobserved(body)]
    if waits:
        yield _issue("unobserved_response", "Delayed response completion is unobserved in tickets " + ", ".join(waits),
                     "In each affected ticket, await requestfinished or requestfailed for the delayed request "
                     "and page processing, or a request-specific page-side signal. Frames alone are insufficient.")
    yield from _proof_helpers(draft, bodies, checks)


def _live_count(spec):
    if not re.search(r"\b(?:real|live) (?:seeded )?server\b", spec) or not re.search(
            r"\b(?:open now|time[- ]dependent|current time|wall clock|system clock)\b", spec):
        return False
    for line in spec.splitlines():
        if re.search(r"\b(?:\d+|one|two|three) filtered (?:results?|items?|rows?|match(?:es)?)\b", line):
            if not re.search(r"page\.route|\b(?:stubbed|mocked|routed|frozen|controlled|fixed clock)\b"
                             r"|\b(?:never|do not|must not) assert\b", line):
                return True
    return False


def _unobserved(body):
    body = body.lower()
    delayed = re.search(r"\b(?:held|delayed|older|stale|hold|delay)\b[^.\n]{0,48}"
                        r"\b(?:request|response)\b(?! proof\b)", body)
    wait = re.search(r"requestanimationframe|animation frames?|\bsettle\b|waitfortimeout", body)
    signal = re.search(r"\b(?:requestfinished|requestfailed|page-side signal)\b", body)
    return delayed and wait and not signal


def _proof_instructions(body):
    """Only operative instructions, not citations or explicit exclusions of npm installs."""
    body = body.lower().partition("\n## reference")[0]
    body = "\n".join(line for line in body.splitlines() if not line.startswith(("source:", "docs:")))
    return re.sub(r"\b(?:no|without|never|do not|avoid|skip) (?:run(?:ning)? )?`?npm ci\b", "", body)


def _proof_helpers(draft, bodies, checks):
    instructions = {n: _proof_instructions(body) for n, body in bodies.items()}
    text = "\n".join(instructions.values())
    sources = [line.lower() for line in commands.optional(draft / "map.md").text.splitlines()
               if re.search(r"https?://\S+", line)]
    apis = (("Node test reporter", ("--test-reporter", "test:fail", "test reporter", "details.error.cause"),
             ("reporter", "test:fail")),
            ("path.matchesGlob", ("path.matchesglob",), ("matchesglob",)),
            ("git archive", ("git archive",), ("git archive", "git-archive")),
            ("npm ci", ("npm ci",), ("npm ci", "npm-ci")))
    missing = [name for name, tokens, labels in apis
               if any(token in text for token in tokens)
               and not any(label in line for line in sources for label in labels)]
    if missing:
        yield _issue("missing_proof_sources", "Missing map.md sources for " + ", ".join(missing),
                     "Add a source line in map.md naming each API or command, the behavior relied on "
                     "and its documentation URL.")
    if "git archive" not in text or "npm ci" not in text:
        return
    # Associate install prerequisites with named Node proof helpers across ticket boundaries.
    helpers = set()
    for n, body in instructions.items():
        if "npm ci" in body and "git archive" in body:
            for check in checks[n]:
                script = re.fullmatch(r"node\s+(\S+\.[cm]?js)(?:\s+.*)?", check.command)
                if script and script[1].lower() in body.partition("## done when")[0]:
                    helpers.add(script[1])
    incomplete = [str(n).zfill(2) for n, group in checks.items()
                  if any(not c.needs and any(c.command.split()[:2] == ["node", path] for path in helpers)
                         for c in group)]
    if incomplete:
        yield _issue("missing_proof_prerequisites", "Archive install prerequisites missing in tickets "
                     + ", ".join(incomplete), "Declare needs npm registry access or a warm cache on each affected "
                     "proof check, or use a private copy of installed dependencies. Setup failures never prove red.")


def issues(draft, top, *, browser=False):
    """Collect graph errors and parse existing checks without running any project commands."""
    draft, top = Path(draft), Path(top)
    draft = top / draft if not draft.is_absolute() else draft
    graph = tickets.Graph(tickets.ticket_files(tickets.ticket_folder(draft)))
    _, ready, unfinished = lint.readiness(graph)
    errors, _ = lint.problems(graph, ready, unfinished)
    if not graph.order:
        errors.append("Draft has no tickets.")
    result = [_issue("draft_graph", error, "Repair the ticket graph and rerun the plan check.") for error in errors]
    bodies, checks = {}, {}
    for number in graph.order:
        if graph.stat[number] == "parked":
            continue
        text = Path(graph.path[number]).read_text(encoding="utf-8").partition("\n## Answer")[0]
        bodies[number] = re.sub(r"(?ims)^## Not in this ticket\b.*?(?=^## |\Z)", "", text)
        try:
            checks[number] = proof.checks_in(text)
        except proof.ParseError:
            result.append(_issue("draft_check_syntax", "Invalid Done when check block in ticket %02d." % number,
                                 "Use a fenced check block with $ command, exit, prints and optional needs lines."))
            checks[number] = []
    if browser and bodies:
        doc = commands.optional(commands.resolve(draft, top))
        result.extend(_browser_checks(draft, doc, bodies, checks))
    return result
