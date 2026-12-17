"""The plan check and lint behind `flow-status.py --check` and `--lint`: errors and warnings for a plan's
tickets and commands.md."""

import json
import os
import re
import shlex
import shutil

from feature_flow.plan import commands as plan_commands, floor_patterns, proof, specialties, stories, tickets


def _env(name, default):
    return os.environ.get(name) or default


def _under(cwd, path):
    """path read from cwd: the path itself when cwd is None or the path is absolute."""
    return path if cwd is None else os.path.join(cwd, path)


# a copy of feature_flow/cli.py COMMANDS (this package may not import the CLI); a test pins the two together
CONDUCTOR_COMMANDS = ("start", "next", "prompt", "verdict", "plan-prompt", "plan-review-prompt", "plan-accept", "reset",
                      "resume", "fast", "scouts", "scout-prompt", "plan-scouts", "plan-scout-prompt", "consult-prompt",
                      "budget", "replan-prompt", "brainstorm-prompt", "asked", "repair-check", "mode", "add-check",
                      "decide", "propose", "plan-steps", "depth", "mode-fit")
_STATES = r"parked|wontfix|needs-triage|needs-info|ready-for-human"
_CONDUCTOR_TEXT = re.compile(
    r"\bstatus:\s*(?:%s|waiting)(?![\w-])"
    r"|\b(?:set|mark|change|move)\b.{0,60}?(?<![\w-])(?:%s)(?![\w-])"
    r"|(?<![\w-])(?:flow|flow-trust)\.py\s+(?:--after-build\s+\S+\s+\S+\s+)?\S+\s+(?:%s)(?![\w-])"
    r"|(?<![\w-])feature-flow\s+(?:resume|reset|start|next|verdict|blocks\s+propose)(?![\w-])"
    % (_STATES, _STATES, "|".join(re.escape(c) for c in CONDUCTOR_COMMANDS)), re.IGNORECASE)


def conductor_text_problems(label, lines):
    """One error per line of a ticket, above its `## Answer`, that sets a conductor state or runs a conductor
    command. The header's first `Status:` line is skipped."""
    errors = []
    header = next((i for i, line in enumerate(lines[:20]) if line.startswith("Status:")), None)
    for i, line in enumerate(lines):
        if line.startswith("## Answer"):
            break
        found = None if i == header else _CONDUCTOR_TEXT.search(line.replace("`", ""))
        if found:
            errors.append("%s: line %d sets a conductor state or runs a conductor command (%s): only the "
                          "orchestrator does that. A ticket records its results and resolves (plan guide, ticket "
                          "rule 14)" % (label, i + 1, found.group(0)))
    return errors


def lint(g, plan_dir, cwd=None):
    """(errors, warnings) the stricter plan lint adds to --check: every ticket carries a check block or
    says `Check: none <why>`, and commands.md names a Test command that can be found. Paths are read under
    cwd when given."""
    errors, warnings = [], []
    errors += [proof.describe(issue) for issue in proof.plan_issues(_under(cwd, plan_dir))]
    for t in g.order:
        lab = g.lab[t]
        if g.typ.get(t) == "settle":
            continue
        if t not in g.haslevel:
            warnings.append("%s: no `Level:` line. set 1, 2 or 3 (plan guide, ticket rule 8a); without it the "
                            "ticket gets the review rules of 0.8.0" % lab)
        lines = tickets.records(_under(cwd, g.path[t]))
        has_block = any(line.startswith("```check") for line in lines)
        none = next((line for line in lines[:20] if line.startswith("Check:")), None)
        if none is not None:
            reason = none[len("Check:"):].strip()
            if not reason.lower().startswith("none") or not reason[4:].strip(" \t:-"):
                errors.append(lab + ": `Check:` must read `Check: none <why>`")
        elif not has_block:
            errors.append(lab + ": no check block. add one under Done when, or `Check: none <why>` in the header")
        errors += conductor_text_problems(lab, lines)
        for line in lines:
            if line.strip().startswith("##"):
                continue
            for ref in re.findall(r"`([A-Za-z0-9_./-]+/[A-Za-z0-9_.-]+\.[A-Za-z0-9]+)`", line):
                if "new" not in line.lower() and "plans/" not in ref and not os.path.exists(_under(cwd, ref)):
                    warnings.append("%s: names `%s`, which does not exist here (say `new` if it will be created)" % (lab, ref))
    path = _under(cwd, plan_commands.resolve(plan_dir, cwd or "."))
    doc = plan_commands.read(path) if os.path.isfile(path) else None
    test = doc.value("Test").strip() if doc else ""
    if doc is None:
        errors.append("commands.md is missing")
    elif not test:
        errors.append("commands.md has no Test command (a placeholder in angle brackets does not count)")
    else:
        try:
            first = shlex.split(test, posix=(os.name != "nt"))[0].strip("\"'")
        except (ValueError, IndexError):
            first = test.split()[0]
        if "=" not in first and shutil.which(first) is None and first not in ("cd", "set", "export"):
            warnings.append("commands.md Test starts with `%s`, which is not on PATH here" % first)
    if doc:
        errors.extend(doc.errors)
        text = doc.text
        for rule in plan_commands.paths(doc.value("Rules")):
            if not os.path.isfile(_under(cwd, rule)):
                warnings.append("commands.md Rules: names `%s`, which does not exist here" % rule)
        errors += floorguard_problems(text, cwd)
        if doc.value("Health").strip().lower() not in ("", "on", "off"):
            errors.append("commands.md Health: must be on or off (off turns pyrepnix's code health report off)")
        shared = os.path.abspath(path) == os.path.abspath(plan_commands.project(cwd or "."))
        if shared:
            spec = plan_commands.optional(_under(cwd, os.path.join(plan_dir, "spec.md")))
            if spec.value("Mode"):
                text = "Mode: " + spec.value("Mode") + "\n" + text
        errors += stories.problems(g, text, shared=shared)
    flow_errors, flow_warnings = flow_problems(plan_dir, cwd)
    errors += flow_errors
    warnings += flow_warnings
    return errors, list(dict.fromkeys(warnings))


def flow_problems(plan_dir, cwd=None):
    """(errors, warnings) for the plan's flow.json, read as admission reads it; none when the plan has none."""
    path = _under(cwd, os.path.join(plan_dir, "flow.json"))
    if not os.path.isfile(path):
        return [], []
    from feature_flow.infra.block_evidence import reject_constant, unique_object
    from feature_flow.plan import block_catalog

    try:
        with open(path, encoding="utf-8") as f:
            flow = json.loads(f.read(), object_pairs_hook=unique_object, parse_constant=reject_constant)
        found = block_catalog.validate_flow(flow)
    except block_catalog.BlockValidationUnavailable:
        return [], ["flow.json not validated: install feature-flow-cli[blocks]"]
    except (OSError, ValueError, RecursionError) as err:
        return ["flow.json: %s" % err], []
    if found["valid"]:
        return [], _context_warnings(flow) + _class_warnings(flow)
    # One line, the first issue leading: a floor failure has two (the changed step, then the skipped check).
    return ["flow.json: " + "; ".join("%s: %s" % (i["path"], i["message"]) for i in found["issues"][:3])], []


def _context_warnings(flow):
    """One warning per step of a version 3 flow that carries a context: its step, length and first 200 characters."""
    if not isinstance(flow, dict) or flow.get("version") != 3:
        return []
    from feature_flow.plan.block_context import context_of

    found = []
    for step in flow["steps"]:
        text = context_of(step)
        if text is not None:
            cut = text[:200].replace("\r\n", " ").replace("\n", " ").replace("\r", " ")
            found.append('flow.json step %s carries a context (%d characters): "%s%s"' % (
                step["id"], len(text), cut, "..." if len(text) > 200 else ""))
    return found


def _class_warnings(flow):
    """The ratchet class of a version 3 flow against its mode template, when the user must say yes to it."""
    if not isinstance(flow, dict) or flow.get("version") != 3:
        return []
    from feature_flow.plan.block_modes_v3 import mode_flow_v3
    from feature_flow.plan.block_ratchet import classify

    found = classify(mode_flow_v3(flow["flow"]), flow)
    if found["class"] not in ("looser", "scope"):
        return []
    why = "; ".join(item["why"] for item in found["changes"] if item["class"] == found["class"])
    return ["flow.json is class %s against the %s template (approving the plan accepts it): %s" % (
        found["class"], flow["flow"], why)]


def floorguard_problems(text, cwd=None):
    """Errors in the patterns file a commands.md text's `Floorguard:` line names: missing or malformed."""
    name = tickets.commands_text_value(text, "Floorguard").strip()
    if not name:
        return []
    try:
        with open(_under(cwd, name), encoding="utf-8") as f:
            floor_patterns.parse(f.read(), name)
    except OSError:
        return ["commands.md Floorguard: names `%s`, which does not exist" % name]
    except (UnicodeDecodeError, floor_patterns.BadPatterns) as err:
        return ["commands.md Floorguard: %s" % err]
    return []


def specialty_problems(g, plan_dir, cwd=None):
    """Errors in the plan's specialty registry, defaults and ticket selectors."""
    try:
        registry = specialties.load_specialties(_under(cwd, plan_dir))
    except ValueError as err:
        return [str(err)]
    errors = []
    commands = _under(cwd, plan_commands.resolve(plan_dir, cwd or "."))
    if os.path.isfile(commands):
        try:
            defaults = specialties.feature_defaults("\n".join(tickets.records(commands)))
            specialties.validate_fields(defaults, registry, defaults=True)
        except ValueError as err:
            errors.append("commands.md: %s" % err)
    for t in g.order:
        try:
            fields = specialties.ticket_fields("\n".join(tickets.records(_under(cwd, g.path[t]))))
            specialties.validate_fields(fields, registry)
        except ValueError as err:
            errors.append("%s: %s" % (g.lab[t], err))
    return errors


def _check(g, ready, nready, unfinished, out, extra=([], [])):
    errors, warnings = problems(g, nready, unfinished, extra)
    for w in warnings:
        out.write("warning: " + w + "\n")
    if errors:
        for e in errors:
            out.write(e + "\n")
        return 1
    out.write("OK: %d tickets, %d ready now\n" % (len(g.order), nready))
    return 0


def readiness(g):
    """(ready {ticket: bool}, how many are ready, how many are not resolved or parked)."""
    ready = {}
    for t in g.order:
        ready[t] = g.stat[t] == "open" and not g.blockers(t)
    unfinished = sum(1 for t in g.order if g.stat[t] not in ("resolved", "parked"))
    return ready, sum(1 for t in g.order if ready[t]), unfinished


def plan_problems(plan_dir, cwd=None, strict=True):
    """(errors, warnings) of `--lint` (strict) or `--check` for the plan in plan_dir, as lists, in the order the
    command prints them; files the tickets name are looked up under cwd (None: the working folder)."""
    folder = tickets.ticket_folder(plan_dir)
    paths = tickets.ticket_files(_under(cwd, folder)) if os.path.isdir(_under(cwd, folder)) else []
    if not paths:
        return ["no tickets in %s" % folder], []
    first = []
    learnings = os.path.join(plan_dir, "learnings.md")
    if os.path.isfile(_under(cwd, learnings)):
        lines = sum(1 for line in tickets.records(_under(cwd, learnings)) if line.strip(" \t\n\v\f\r") != "")
        if lines > 40:
            first.append("learnings.md has %d lines. every session reads it, so a human should prune it" % lines)
    g = tickets.Graph(paths)
    ready, nready, unfinished = readiness(g)
    errors, warnings = lint(g, plan_dir, cwd) if strict else ([], [])
    errors.extend(specialty_problems(g, plan_dir, cwd))
    errors, warnings = problems(g, nready, unfinished, (errors, warnings))
    return errors, first + warnings


def problems(g, nready, unfinished, extra=([], [])):
    """(errors, warnings) of the plan check, with the lint's extra (errors, warnings) added."""
    errors = list(extra[0])
    warnings = []
    for t in g.order:
        lab = g.lab[t]
        if t in g.dup:
            errors.append(lab + ": two tickets share this number")
        if not g.hasstatus[t]:
            errors.append(lab + ": no Status line in the first 20 lines")
        elif g.stat[t] == "unknown":
            errors.append(lab + ": unrecognised Status value")
        if not g.hasdone[t]:
            errors.append(lab + ": no ## Done when section")
        if t in g.hastf and g.tf[t] not in ("yes", "no"):
            errors.append(lab + ": Test first must be yes or no")
        if t in g.hasreview and g.review[t] not in ("full", "auto"):
            errors.append(lab + ": Review must be full or auto")
        if t in g.haslevel and g.level[t] not in ("1", "2", "3"):
            errors.append(lab + ": Level must be 1, 2 or 3")
        if t in g.hastouches and not g.touches[t]:
            errors.append(lab + ": Touches must name at least one path")
        for d in g.blk[t]:
            if d == t:
                errors.append(lab + ": blocked by itself")
            elif d not in g.seen:
                errors.append("%s: blocked by %d, which does not exist" % (lab, d))

    placed = set()
    progress = True
    left = len(g.order)
    while progress and left > 0:
        progress = False
        for t in g.order:
            if t in placed:
                continue
            if all(not (d in g.seen and d != t and d not in placed) for d in g.blk[t]):
                placed.add(t)
                progress = True
                left -= 1
    if left > 0:
        errors.extend(g.lab[t] + ": part of a dependency cycle" for t in g.order if t not in placed)
    if nready == 0 and unfinished > 0:
        errors.append("no ticket is ready to start")

    reach = set()
    for _ in range(len(g.order)):
        changed = False
        for t in g.order:
            for d in g.blk[t]:
                if d not in g.seen:
                    continue
                if (t, d) not in reach:
                    reach.add((t, d))
                    changed = True
                for x in g.order:
                    if (d, x) in reach and (t, x) not in reach:
                        reach.add((t, x))
                        changed = True
        if not changed:
            break
    for t in g.order:
        for m in g.mentions.get(t, []):
            if m == t or m not in g.seen or (t, m) in reach or (m, t) in reach:
                continue
            warnings.append("%s: mentions ticket %s but is not ordered against it. add it to Blocked by, or reword"
                            % (g.lab[t], g.lab[m]))
    return errors, warnings + list(extra[1])
