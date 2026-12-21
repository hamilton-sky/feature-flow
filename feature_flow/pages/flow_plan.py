"""The Plan and Build steps of the guided flow's page (feature_flow/pages/flow_page.py), and the plan-yes card's choices.

The Plan step shows the drafted plan: its tickets and their order, the build flow (each ticket's level and review),
how many tickets can build at once (lanes.plan_width) and the checks every ticket must pass. Its choices are the
mode, the lanes and which tickets get a full review. While the plan is a draft (.feature-flow/state/draft/), the
page's picks are written into the draft's commands.md (`Mode:`, `Lanes:`) and tickets (`Review: full`), so one
yes approves the plan and its build flow together and they are frozen with it. An accepted plan only shows: change
it with a re-plan. The Build step shows how far the run is.
"""

import os
import re
from pathlib import Path

from feature_flow.conductor import lane_policy, lanes
from feature_flow.infra import plan_approval
from feature_flow.pages import activity
from feature_flow.verify import gate
from feature_flow.plan import status
from feature_flow.plan import block_progress, builders, commands, draft_edit, modes, reality, specialties, tickets

PLAN_KEYS = ("profile", "lanes", "gate", "full_review")
GATE_CHOICES = ("each", "batch 2", "batch 3", "batch 5", "end")
GATE_NOTES = {"each": "the full gate, Done when and a review after every ticket",
              "end": "cheap checks after each ticket; the full gate, Done when and one review at the end",
              "batch": "cheap checks after each ticket; the full gate, Done when and one review every %s tickets"}
BUILDER_NOTES = {"frontend": "user interface code: reuse the folder's components and styles",
                 "backend": "server, library or command line code: check every outside input where it enters",
                 "docs": "documentation: every command, flag and path named must exist in the code"}
DEFAULT_PREFIX = "specialty-default-"
TICKET_PREFIX = "specialty-ticket-"
BUILDER_KEY = "builder-"
INHERIT = "@inherit"
# The existing Builder pick sends "none" to clear the ticket's field.
BUILDER_NO_OVERRIDE = "none"
BUILDER_DISABLED = "@none"


def is_plan_key(key):
    return key in PLAN_KEYS or key.startswith((BUILDER_KEY, DEFAULT_PREFIX, TICKET_PREFIX))


MODE_NOTES = {"small": "one builder takes small tickets in batches, and one review of the whole feature at the end",
              "feature": "two reviewers side by side on each ticket, and one review of the whole round",
              "careful": "the full gate and two reviewers on every ticket, and at most 2 lanes",
              "fix": "one review per ticket",
              "explore": "built as feature: two reviewers side by side on each ticket, one review of the round"}
PLAN_MODES = ("small", "feature", "careful")  # what the Plan step offers; fix and explore show when the plan has them
CHECKS = ("gate", "floor guard", "footprint", "done when", "test first")


class Plan:
    """A plan folder (the draft, or the accepted plan) read for the page."""

    def __init__(self, folder, environ=None):
        self.folder = Path(folder)
        self.commands = commands.resolve(self.folder)
        self.doc = commands.optional(self.commands)
        self.graph = tickets.Graph(tickets.ticket_files(tickets.ticket_folder(self.folder, environ)))

    def value(self, key):
        return self.doc.value(key).strip()

    def mode_profile(self):
        """(mode, profile) the plan's Mode: or Profile: line names; ("", "normal") for neither or a bad name."""
        try:
            mode, profile = modes.resolve({}, commands.mode(self.folder), self.value("Profile"))
        except modes.UnknownProfile:
            return "", "normal"
        return mode, profile or "normal"

    def profile(self):
        return self.mode_profile()[1]

    def mode(self):
        """The plan's mode, with an old plan's profile named as its mode (normal as fix)."""
        mode, profile = self.mode_profile()
        return mode or {"normal": "fix"}.get(profile, profile)

    def width(self):
        return status.width_of(self.graph, str(self.commands))

    def gate(self):
        """The plan's gate cadence (each, batch N, end), with the profile's default; "off unsafe" when it is off."""
        from feature_flow.conductor.settings import gate_every
        try:
            on, every = gate_every(self.value("Gate"), self.profile())
        except ValueError:
            return "each"
        return "off unsafe" if not on else "each" if every == 1 else "end" if every == 0 else "batch %d" % every

    def lanes_cap(self, profile=None):
        if self.graph.story and self.gate() != "off unsafe":
            return 1
        return lane_policy.CAPS.get(profile or self.profile(), lanes.MAX_LANES_PLAN)

    def full_review(self):
        g = self.graph
        return [g.lab[t] for t in g.order if g.review.get(t) == "full"]


def flowchart(plan):
    g = plan.graph
    lines = ["flowchart TD"]
    for t in g.order:
        title = re.sub(r"[\[\]\"|{}()<>]", " ", g.title[t]).strip() or g.lab[t]
        lines.append('  T%s["%s"]' % (g.lab[t], title[:60]))
    for t in g.order:
        for b in g.blk[t]:
            if b in g.seen:
                lines.append("  T%s --> T%s" % (g.lab[b], g.lab[t]))
    return "\n".join(lines)


def plan_gate_default(profile):
    from feature_flow.conductor.settings import GATE_DEFAULTS
    return GATE_DEFAULTS.get(profile, "each")


def gate_note(cadence):
    if cadence.startswith("batch "):
        return GATE_NOTES["batch"] % cadence.split()[1]
    return GATE_NOTES.get(cadence, "")


def checks_text(plan):
    """The checks every ticket must pass, as markdown: the gate's commands, and what the plan relaxed or turned off."""
    from feature_flow.verify import floorguard
    gate_cmds = [k for k in gate.KEYS + ("Quick",) if plan.value(k)] + ["Check %s" % p for p, _ in
                                                                      plan.doc.checks]
    cadence = plan.gate()
    off = cadence == "off unsafe"
    cats, why, problem = floorguard.plan_allow(plan.doc.text)
    out = ["- **Gate**: %s" % ("**off (unsafe)**: no command runs after a build" if off else
                                ", ".join("`%s`" % c for c in gate_cmds) or "no commands")]
    out.extend("- **Invalid commands.md** " + error for error in plan.doc.errors)
    if not off:
        out.append("- **When**: `Gate: %s`, %s" % (cadence, gate_note(cadence)))
    out.append("- **Floor guard**: %s" % (problem if problem else "relaxed for %s, because %s" % (cats, why) if cats
                                          else "skipped or deleted tests, silenced checks and edited config fail"))
    out.append("- **Footprint**: a build may change only its ticket's `Touches:` paths")
    first = [plan.graph.lab[t] for t in plan.graph.order if plan.graph.tf.get(t) == "yes"]
    out.append("- **Done when**: each ticket's check block%s" % (
        ", off with the gate" if off else "" if cadence == "each" else ", run at the checkpoint"))
    out.append("- **Test first**: %s" % ("tickets %s prove a failing test first" % ", ".join(first) if first else "no ticket asks for it"))
    return "\n".join(out)


def profile_options(profiles, selected):
    options = [{"value": name, "label": name.capitalize()} for name in profiles]
    if selected is not None and selected not in profiles and selected != "none":
        options.append({"value": selected, "label": "Unregistered profile (%s)" % selected})
    return options


def specialty_section(graph, registry, defaults, fields, draft):
    choices = []
    roles = [role for role in specialties.ROLES if role != "builder"]
    default_group = "Feature defaults"
    for role, label in specialties.LABELS.items():
        selected = defaults.get(role)
        choices.append({"key": DEFAULT_PREFIX + role, "label": label, "group": default_group,
                        "kind": "one", "value": selected if selected is not None else "none",
                        "options": [{"value": "none", "label": "None"}] +
                        profile_options(registry[role], selected)})
    rows = []
    default_labels = ["%s: `%s`" % (specialties.LABELS[r], p) for r, p in defaults.items() if p != "none"]
    if default_labels:
        rows.append("**Feature defaults** · " + ", ".join(default_labels))
    for t in graph.order:
        group = "%s %s" % (graph.lab[t], graph.title[t])
        for role in roles:
            selected = fields[t].get(role)
            choices.append({"key": TICKET_PREFIX + role + "-" + graph.lab[t], "label": specialties.LABELS[role],
                            "group": group, "kind": "one", "value": selected if selected is not None else INHERIT,
                            "options": [{"value": INHERIT, "label": "Use feature default"},
                                        {"value": "none", "label": "None"}] +
                            profile_options(registry[role], selected)})
        overrides = []
        for role, profile in fields[t].items():
            if profile == "none" and defaults.get(role, "none") == "none":
                continue
            overrides.append("%s: %s" % (specialties.LABELS[role], "None" if profile == "none" else "`%s`" % profile))
        if overrides:
            rows.append("**Ticket %s** · %s" % (graph.lab[t], ", ".join(overrides)))
    if draft:
        rows.insert(0, "Tickets use the feature defaults unless you choose a profile or select None. "
                        "The Tester default also guides feature acceptance. A ticket’s Tester choice guides its own consultation.")
    if rows:
        return {"title": "Specialist profiles", "kind": "text", "markdown": "\n\n".join(rows), "items": [],
                "step": "Plan", "choices": choices if draft else []}
    return None


def sections(folder, draft, environ=None):
    """(the Plan step's summary, its sections) for the plan in folder; draft says whether its picks can be written."""
    plan = Plan(folder, environ)
    g = plan.graph
    profile, mode = plan.profile(), plan.mode()
    wide, waits = plan.width()
    lanes_value = (plan.value("Lanes") or "1").lower()
    rows = ["| Ticket | Level | Review | Touches |", "|---|---|---|---|"]
    for t in g.order:
        review = "full: spec, then quality" if g.review.get(t) == "full" else mode
        rows.append("| %s %s | %s | %s | %s |" % (g.lab[t], g.title[t].replace("|", "/"), g.level.get(t, "-"), review,
                                                ", ".join("`%s`" % p for p in g.touches.get(t, [])) or "none"))
    width_md = "Up to %d ticket%s can build at once." % (wide, "" if wide == 1 else "s")
    width_md += " " + status.starts_text(g, plan.commands, None, wide, env=environ, plan_dir=plan.folder) + "."
    if waits:
        width_md += " At full width, " + "; ".join("%s waits for %s: %s" % (g.lab[t], g.lab[o], why) for t, o, why in waits[:6]) + "."
    plan_md = "%d tickets. %s\n\n```mermaid\n%s\n```\n\n%s" % (len(g.order), width_md, flowchart(plan), "\n".join(rows))
    cap = min(wide or 1, plan.lanes_cap())
    lanes_options = [{"value": "auto", "label": "Auto (%d)" % max(1, cap)}] + [
        {"value": str(n), "label": str(n)} for n in range(1, lanes.MAX_LANES_PLAN + 1)]
    choices = [
        {"key": "profile", "label": "Mode", "kind": "one", "value": mode,
         "about": "What kind of work this is: it sets how much review each ticket gets while it builds.",
         "options": [{"value": m, "label": m.capitalize(), "note": MODE_NOTES.get(m, "")} for m in
                     PLAN_MODES + (() if mode in PLAN_MODES else (mode,))]},
        {"key": "lanes", "label": "Tickets building at once", "kind": "one",
         "value": lanes_value if lanes_value in ("auto", "1", "2", "3", "4") else "1", "options": lanes_options,
         "about": "Tickets that touch different files can build side by side, each in its own worktree.",
         "note": "Auto takes the plan's width, at most %d in this mode. FLOW_LANES still overrides it." % plan.lanes_cap()},
    ]
    cadence = plan.gate()
    if cadence != "off unsafe":
        choices.append({"key": "gate", "label": "When the full gate and review run", "kind": "one",
                        "about": "The gate runs your test command and checks; sooner catches a break sooner, later is faster.",
                        "value": cadence, "options": [{"value": v, "label": v.capitalize(), "note": gate_note(v)} for v in
                                                      GATE_CHOICES + (() if cadence in GATE_CHOICES else (cadence,))],
                        "note": "The %s mode's default is %s. A level 3 ticket keeps its own review either way."
                                % (mode, plan_gate_default(profile))})
    choices += [
        {"key": "full_review", "label": "Tickets with a full review (spec, then quality)", "kind": "some",
         "about": "A full review checks the ticket against its spec first, then its code quality. Pick the risky ones.",
         "value": plan.full_review(), "options": [{"value": g.lab[t], "label": "%s %s" % (g.lab[t], g.title[t])}
                                                  for t in g.order]},
    ]
    registry = specialties.load_specialties(plan.folder)
    commands_text = plan.doc.text
    defaults = specialties.feature_defaults(commands_text)
    fields = {t: specialties.ticket_fields(Path(g.path[t]).read_text(encoding="utf-8")) for t in g.order}
    for t in g.order:
        selected = fields[t].get("builder")
        hint = builders.suggest(g.touches.get(t))
        choices.append({"key": BUILDER_KEY + g.lab[t], "label": "Builder notes for %s %s" % (g.lab[t], g.title[t]),
                        "kind": "one", "value": BUILDER_NO_OVERRIDE if selected is None else
                        BUILDER_DISABLED if selected == "none" else selected,
                        "options": [{"value": BUILDER_NO_OVERRIDE, "label": "Use feature default"},
                                    {"value": BUILDER_DISABLED, "label": "None"}] +
                        profile_options(registry["builder"], selected),
                        "note": "Its paths suggest %s." % hint if hint else "Its paths suggest none."})
    build_md = checks_text(plan) + ("\n\nAdd a check by asking in the chat: a `Typecheck:`, `Security:` or `Check <path>:` "
                                    "line goes into commands.md. Relaxing one needs a reason, and turning the gate off is "
                                    "marked unsafe.\n\nBuilder notes add a short guide to one ticket's build: %s."
                                    % "; ".join("**%s**, %s" % (n.capitalize(), BUILDER_NOTES[n]) for n in builders.NAMES)
                                    if draft else "")
    shared = plan.commands != plan.folder / "commands.md"
    if shared:
        choices = [item for item in choices if item["key"] not in ("lanes", "gate")]
    out = [{"title": "Plan", "kind": "text", "markdown": plan_md, "items": [], "step": "Plan",
            "ask_about": ["%s %s" % (g.lab[t], g.title[t]) for t in g.order]},
           {"title": "Build flow", "kind": "text", "markdown": build_md, "items": [], "step": "Plan",
            "choices": choices if draft else []}]
    specialization = specialty_section(g, registry, defaults, fields, draft)
    if specialization:
        if shared:
            specialization["choices"] = [item for item in specialization["choices"]
                                         if not item["key"].startswith(DEFAULT_PREFIX)]
        out.append(specialization)
    lanes_said = "lanes auto (%d)" % max(1, cap) if lanes_value == "auto" else "%s lane%s" % (lanes_value, "" if lanes_value == "1" else "s")
    return "%d tickets, %s, %s" % (len(g.order), mode, lanes_said), out


def build_section(folder, top, feature, environ=None):
    """The Build step state, summary, ticket statuses and saved run evidence for an accepted plan."""
    g = Plan(folder, environ).graph
    done = sum(1 for t in g.order if g.stat[t] in ("resolved", "parked"))
    state = "done" if g.order and done == len(g.order) else "current"
    summary = "%d of %d tickets done" % (done, len(g.order))
    flow = block_progress.collect(top, feature, plan_folder=folder)
    info = activity.summary(flow, {g.lab[t]: g.title[t] for t in g.order}, len(g.order) - done,
                            (Path(folder) / "flow.json").is_file())
    rows = ["| Ticket | Status |", "|---|---|"]
    for t in g.order:
        current = info["assignments"].get(g.lab[t], g.stat[t])
        rows.append("| %s %s | %s |" % (g.lab[t], g.title[t].replace("|", "/"), current))
    out = [{"title": "Build", "kind": "text", "markdown": "\n".join(rows), "items": [], "step": "Build",
            "activity": info}]
    items, run = reality.for_plan(folder, feature, top=top, environ=environ)
    if any(item["changed"] is not None for item in items):
        out.append({"title": "Plan vs reality", "kind": "text", "markdown": reality.markdown(items, run), "items": [],
                    "step": "Build"})
    if info["watch"]:
        state = "current"
    if any(check["status"] != "passed" for check in flow["checks"]):
        state = "current"
        summary += ", block verification open"
    elif flow["status"] != "available" and (Path(folder) / "flow.json").exists():
        state = "current"
        summary += ", block evidence " + flow["status"]
    out.append({"title": "Flow", "kind": "text", "markdown": flow_markdown(flow), "items": [], "step": "Build"})
    return state, summary, out


def flow_markdown(flow):
    """Render each saved record as literal text, with labels before every untrusted line."""
    def literal(fields):
        lines = []
        for name, value in fields:
            if value is None:
                continue
            text = str(value).encode("utf-8", errors="backslashreplace").decode("utf-8")
            first, *rest = text.splitlines() or [""]
            lines.append(f"{name}  {first}")
            lines.extend(f"  | {line}" for line in rest)
        return "\n".join(["```text", *lines, "```"])

    fields = [("Plan revision", flow.get("plan_revision")), ("Mode", flow.get("mode")),
              ("Flow digest", flow.get("flow_digest")), ("Evidence", flow["status"].capitalize()),
              ("State integrity", flow["state_integrity"].replace("_", " ").capitalize()),
              ("Reason", flow.get("reason")), ("Next action", flow.get("next_action") or "Not recorded")]
    if "pending" in flow:
        fields.insert(0, ("Current step", flow["current_step"] or "none"))
    parts = [literal(fields)]
    for item in flow.get("pending", {}).get("decisions", []):
        parts.append(literal([("Decision", item["step"]), ("Ticket", item["ticket"]), ("Answered by", item["by"]),
                              ("Options", ", ".join(item["options"])), ("Default", item["default"])]))
    for row in flow.get("changes", []):
        fields = [("Change", row["digest"][:12]), ("Class", row["class"]), ("Outcome", row["outcome"]),
                  ("Digest", row["digest"]), ("By", row["by"]), ("Summary", row["summary"])]
        if row["outcome"] == "pending":
            fields += [("Approve", "feature-flow blocks propose %s --approve %s" % (flow["feature"], row["digest"])),
                       ("Discard", "feature-flow blocks propose %s --discard %s" % (flow["feature"], row["digest"]))]
        parts.append(literal(fields))
    for row in flow.get("routes", []):
        parts.append(literal([("Route", row["step"]), ("Ticket", row["ticket"]), ("Boundary", row["boundary"]),
                              ("Selected", row["selected"]), ("By", row["by"]), ("Reason", row["reason"])]))
    for active in flow["conductor"]:
        fields = [("Conductor phase", active["phase"]), ("Role", active["role"]), ("Ticket", active["ticket"]),
                  ("Lane", active["lane"]), ("Status", active["status"].replace("_", " ")),
                  ("Reason", active["reason"]), ("Next action", active["next_action"])]
        parts.append(literal(fields))
    for row in flow.get("specialty_handoffs", []):
        result = row.get("outcome", {})
        parts.append(literal([("Specialist", row["role"] + " / " + row["profile"]),
                              ("Phase", row["phase"]), ("Ticket", row["ticket"]),
                              ("Lane", row["lane"] or None), ("Selection", row["reason"]),
                              ("Focus", ", ".join(row.get("focus", [])) or None),
                              ("Plan revision", row["plan_revision"]), ("Prompt SHA-256", row["prompt_sha256"]),
                              ("Outcome", result.get("status", "No judged result recorded")),
                              ("Evidence", result.get("evidence")), ("Result revision", result.get("revision"))]))
    for check in flow["checks"]:
        evidence = check.get("evidence") or {}
        attempts = check["attempts"]
        attempt_revision = attempts[-1]["plan_revision"] if attempts else None
        fields = [("Block", check["id"]), ("Check ID", check["check_id"]), ("Ticket", check.get("ticket") or "Feature-wide"),
                  ("Reason", check["reason"]), ("Boundary", check.get("boundary")), ("Result", check["status"]),
                  ("Added in plan revision", check.get("added_in")), ("Last attempt's plan revision", attempt_revision),
                  ("Checked revision", evidence.get("head")), ("Checkout", evidence.get("checkout")),
                  ("Command digest", evidence.get("command_digest")), ("Exit code", evidence.get("exit_code")),
                  ("Timed out", evidence.get("timed_out")), ("Worktree changed", evidence.get("worktree_changed")),
                  ("Output truncated", evidence.get("output_truncated")), ("Output", evidence.get("output"))]
        parts.append(literal(fields))
    for change in flow["revisions"]:
        fields = [("Previous plan revision", change["old_revision"]), ("New plan revision", change["new_revision"]),
                  ("Reason", change["reason"]), ("Added checks", ", ".join(change["added"]))]
        parts.append(literal(fields))
    return "\n\n".join(parts)


def set_header(text, key, value, *, after_metadata=False):
    """A ticket's or commands.md's `Key: value` line set (added after the title block when missing), or removed
    when value is None. Use after_metadata to avoid shifting positional ticket fields down."""
    lines = text.split("\n")
    for i, line in enumerate(lines):
        if line.startswith("## "):
            break
        if line.startswith(key + ":"):
            if value is None:
                del lines[i]
            else:
                lines[i] = "%s: %s" % (key, value)
            return "\n".join(lines)
    if value is None:
        return text
    at = next((i for i, l in enumerate(lines) if l.startswith("Status:")), None)
    if at is None or after_metadata:
        at = next((i for i, l in enumerate(lines) if l.startswith("## ")), len(lines)) - 1
        while at > 0 and lines[at] == "":
            at -= 1
    lines.insert(at + 1, "%s: %s" % (key, value))
    return "\n".join(lines)


def write_specialty_picks(plan, picks, writes, said):
    """Merge all role picks into staged file writes, including any staged Review change."""
    registry = specialties.load_specialties(plan.folder)
    labels = {plan.graph.lab[t]: Path(plan.graph.path[t]) for t in plan.graph.order}
    for key, value in sorted(picks.items()):
        if key.startswith(DEFAULT_PREFIX):
            role = key[len(DEFAULT_PREFIX):]
            path, suffix, description = plan.commands, " default", ""
            clear = "none"
        elif key.startswith(TICKET_PREFIX):
            role, _, label = key[len(TICKET_PREFIX):].partition("-")
            path, suffix, description = labels.get(label), "", " on " + label
            clear = INHERIT
        elif key.startswith(BUILDER_KEY):
            role, label = "builder", key[len(BUILDER_KEY):]
            path, suffix, description = labels.get(label), "", " on " + label
            clear = BUILDER_NO_OVERRIDE
            if value == BUILDER_DISABLED:
                value, clear = "none", INHERIT
        else:
            continue
        if role not in registry or (key.startswith(TICKET_PREFIX) and role == "builder"):
            raise ValueError("the Plan step has no pick %s" % key)
        if path is None:
            raise ValueError("the plan has no ticket %s for %s" % (label, key))
        if not isinstance(value, str) or (value not in registry[role] and value not in (clear, "none")):
            raise ValueError("a %s must be %s or %s, not %r" % (
                role, clear, ", ".join(registry[role]), value))
        header = specialties.LABELS[role] + suffix
        old = writes[path] if path in writes else path.read_text(encoding="utf-8")
        new = set_header(old, header, None if value == clear else value, after_metadata=role != "builder")
        if new != old:
            writes[path] = new
        if new != old or key.startswith(BUILDER_KEY):
            display = "feature default" if value == INHERIT else value
            said.append("%s: %s%s" % (header, display, description))


def apply_picks(folder, picks, *, approval=None, held=False):
    """Write the Plan step's picks into the draft in folder: [what it wrote]. ValueError, and nothing written, for a
    pick it does not know or one the plan cannot take."""
    before = plan_approval.digest(Path(folder), Path(folder).name) if approval is None and draft_edit.locate(folder) else None
    plan = Plan(folder)
    g = plan.graph
    writes = {}
    text = plan.doc.text
    said = []
    new_profile = plan.profile()
    if "profile" in picks:  # the Mode pick; the key keeps its old name in the page's state
        try:
            mode, new_profile = modes.resolve({}, str(picks["profile"]))
        except modes.UnknownProfile as err:
            raise ValueError(str(err))
        mode = mode or "fix"
        new_profile = new_profile or "normal"
        if plan.commands == plan.folder / "commands.md":
            text = set_header(set_header(text, "Profile", None), "Mode", "`%s`" % mode)
        else:
            spec = plan.folder / "spec.md"
            writes[spec] = set_header(spec.read_text(encoding="utf-8"), "Mode", "`%s`" % mode)
        said.append("Mode: %s" % mode)
    if "lanes" in picks:
        value = str(picks["lanes"])
        wide = plan.width()[0]
        if value != "auto" and (not value.isdigit() or not 1 <= int(value) <= lanes.MAX_LANES_PLAN):
            raise ValueError("lanes must be auto or 1 to %d, not %s" % (lanes.MAX_LANES_PLAN, value))
        if value != "auto" and int(value) > max(1, wide):
            raise ValueError("the plan can build only %d ticket(s) at once, so %s lanes would wait" % (wide, value))
        text = set_header(text, "Lanes", "`%s`" % value)
        said.append("Lanes: %s" % value)
    if "gate" in picks:
        from feature_flow.conductor.settings import gate_every
        value = " ".join(str(picks["gate"]).lower().split())
        if plan.gate() == "off unsafe":
            raise ValueError("the plan turns the gate off (`Gate: off unsafe`): turn it on by asking in the chat first")
        if value == "off unsafe":
            raise ValueError("the gate is turned off only by asking in the chat, never from the card")
        try:
            gate_every(value, plan.profile())
        except ValueError as err:
            raise ValueError(str(err).replace("commands.md's Gate: line", "the gate"))
        old_profile = plan.profile()
        shown = not plan.value("Gate") and value == plan_gate_default(old_profile)  # the card's default, not a pick
        if value == plan_gate_default(new_profile) or (shown and new_profile != old_profile):
            text = set_header(text, "Gate", None)  # the mode's default: it follows the mode
            said.append("Gate: %s (the %s default)" % (plan_gate_default(new_profile), modes.OLD_NAMES.get(new_profile) or "fix"))
        else:
            text = set_header(text, "Gate", "`%s`" % value)
            said.append("Gate: %s" % value)
    writes[plan.commands] = text
    if "full_review" in picks:
        wanted = picks["full_review"]
        labels = {g.lab[t]: t for t in g.order}
        if not isinstance(wanted, list) or not all(isinstance(w, str) and w in labels for w in wanted):
            raise ValueError("full_review must be a list of the plan's tickets (%s), not %r" % (", ".join(labels), wanted))
        for label, t in labels.items():
            path = Path(g.path[t])
            old = path.read_text(encoding="utf-8")
            if label in wanted:
                new = set_header(old, "Review", "full")
            else:
                new = set_header(old, "Review", None) if g.review.get(t) == "full" else old
            if new != old:
                writes[path] = new
        said.append("Review: full on %s" % (", ".join(wanted) or "no ticket"))
    write_specialty_picks(plan, picks, writes, said)
    if plan.commands != plan.folder / "commands.md":
        if writes.pop(plan.commands) != plan.doc.text:
            raise ValueError("this plan uses project-wide commands.md. Change shared settings in the project first")
    unknown = sorted(k for k in picks if not is_plan_key(k))
    if unknown:
        raise ValueError("the Plan step has no pick %s" % ", ".join(unknown))
    data = {p: text.replace("\n", os.linesep).encode("utf-8") for p, text in writes.items()}
    if approval is None:
        draft_edit.commit(folder, data, expected=before, held=held)
    else:
        if not approval.get("digest") or approval.get("picks") != picks:
            raise ValueError("Plan choices do not match the approval. Review and approve the Plan again")
        if not draft_edit.commit(folder, data, approval=approval, held=held):
            return ["previously approved choices"]
    return said
