"""Read approved specialty metadata and capture the prompts that used it."""

import hashlib
import json
from pathlib import Path

from feature_flow.conductor import block_targets, paired, prompts, role_events, specialty_plan
from feature_flow.conductor.errors import Stop
from feature_flow.conductor.replies import SECOND, prompt_files
from feature_flow.infra import git
from feature_flow.plan import builders, specialties, tickets


def select(ws, role, *, ticket=None, baseline=""):
    """Return the selection and its immutable plan revision for one handoff.

    Callers that predate the feature pin use their existing phase baseline.
    A generated fix ticket absent from the approval can inherit a feature default.
    """
    revision = approved_revision(ws, baseline)
    if not revision:
        return None
    step = block_targets.extra(ws) if role == "reviewer" and ticket == ws.ticket() else None
    if step and step["specialty"]:  # a Block Flow step's one more review names its own specialty
        return named(ws, role, step["specialty"], revision)
    # Lanes share the main worktree's Git objects and use its plan paths.
    chosen = specialty_plan.read_selection(ws.top, Path.cwd(), revision, ws.plan, ws.commands, ticket).get(role)
    return (chosen, revision) if chosen else None


def named(ws, role, name, revision):
    """The approved registry's specialty `name` of a role, with the plan revision it was read at."""
    text = specialty_plan.read_text(ws.top, Path.cwd(), revision, ws.plan / specialties.REGISTRY_FILE)
    try:
        registry = specialties.parse_registry(text) if text else specialties.BUILTIN_SPECIALTIES
    except ValueError as err:
        raise Stop("invalid specialty configuration at %s: %s" % (revision[:12], err)) from err
    focus = registry.get(role, {}).get(name)
    if focus is None:
        raise Stop("Block Flow names the %s specialty %s, which the plan does not register" % (role, name))
    return specialties.Selection(role, name, tuple(focus), "named by a Block Flow review step", "block"), revision


def approved_revision(ws, baseline):
    return ws.all.get("specialty_sha") or baseline


def deferred_reviewers(ws, folder, nums):
    """Find approved ticket-level reviewer overrides for a combined review."""
    if not nums:
        return []
    revision = approved_revision(ws, ws.all["final_base"])
    rel = specialty_plan.relative_path(ws.top, Path.cwd(), folder)
    if rel is None:
        return []
    found = git._git("--no-replace-objects", "grep", "-l", "-z", "-a", "--no-textconv", "^Reviewer:", revision,
                     "--", ":(literal)" + rel + "/", cwd=ws.top, check=False)
    if found.returncode not in (0, 1):
        raise Stop("cannot read deferred tickets at %s" % revision[:12])
    matches = []
    for entry in found.stdout.split("\0"):
        path = Path(entry.partition(":")[2])
        num = tickets.number(path)
        if num not in nums or path.parent.as_posix() != rel or path.suffix != ".md":
            continue
        path = ws.top / path
        text = specialty_plan.read_text(ws.top, ws.top, revision, path)
        try:
            override = specialties.ticket_fields(text).get("reviewer")
        except ValueError as err:
            raise Stop("invalid reviewer specialty on ticket %s at %s: %s" % (num, revision[:12], err)) from err
        if override is not None:
            matches.append((num, None if override == "none" else select(ws, "reviewer", ticket=path,
                                                                        baseline=revision)))
    return matches


def builder_notes(ws, selected):
    """Keep the shipped legacy builder notes for explicit legacy selections."""
    if selected is None:
        return []
    chosen, revision = selected
    if chosen.source != "ticket" or chosen.profile not in builders.NAMES:
        return []
    name = chosen.profile
    guide = "guides/builders/%s.md" % name
    checkout = Path(ws.scripts).absolute().parent
    installed = ws.top / ".feature-flow"
    for root in (checkout, installed):
        path = root / guide
        note = ""
        if path.is_relative_to(ws.top):
            body = specialty_plan.read_text(ws.top, ws.top, revision, path)
            note = prompts._guide_body(body.replace("\r\n", "\n"))
        if not note and (root == installed or not root.is_relative_to(ws.top)):
            # The trusted runner fingerprints both the user and repository installations.
            if (root != installed or installed.resolve() == installed) and path.resolve().is_relative_to(root.resolve()):
                try:
                    note = prompts._body(path)
                except FileNotFoundError:
                    pass
        if note:
            return prompts.legacy_builder_note(name, note)
    return []


def handoff_id(ws):
    if ws.get("phase") == "test":
        return "test:%s:%s:%s:%s" % (ws.get("test_base"), ws.get("test_mode"),
                                     ws.num("test_attempt"), ws.all.get("specialty_reset", 0))
    return "%s:%d:%d:%s" % (ws.phase_key(), ws.num("final_round"), ws.num("test_attempt"),
                             ws.all.get("specialty_reset", 0))


def stage(ws, phase, specialty, *, ticket=None, part=0, handoff=None):
    """Stage a selected profile until the caller has prepared the whole prompt."""
    if specialty is None:
        return
    chosen, revision = specialty
    pending = vars(ws).setdefault("_specialty_handoffs", [])
    pending.append((part, {
        "phase": phase, "ticket": str(ticket or ws.get("num")), "lane": ws.lane,
        "role": chosen.role, "profile": chosen.profile, "source": chosen.source,
        "reason": chosen.reason, "focus": list(chosen.focus), "plan_revision": revision, "handoff": handoff or handoff_id(ws),
    }))


def deliver(ws, text, *, lane, to_file):
    jobs = []
    if ws.get("phase") in ("review", "final") and "\n%s\n" % SECOND in text:
        jobs = paired.paths(ws)
        parts = text.split("\n%s\n" % SECOND)
        if not jobs or len(parts) != 2:
            raise Stop("invalid paired prompts. Submit a verdict to retry this review")
        paired.bind(ws, parts, to_file=to_file)
        if not to_file:
            text = ("\n%s\n" % SECOND).join(
                part + "\nSession reply file (saved by the session): " + str(path.resolve())
                for part, path in zip(parts, jobs))
    result = prompt_files(ws.state_file, ws.feature, lane, text, jobs) if to_file else text
    record(ws, text, to_file=to_file)
    return result


def record(ws, text, *, to_file=False):
    """Record selected specialties against the actual handoff, preserving pair review boundaries."""
    pending = vars(ws).pop("_specialty_handoffs", [])
    if not pending:
        return
    try:
        rows = json.loads(ws.all.get("specialty_handoffs", "[]"))
        if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
            raise ValueError
    except ValueError as err:
        raise Stop("the specialty handoff history is damaged") from err
    parts = text.split("\n%s\n" % SECOND)
    changed = False
    for part, row in pending:
        body = parts[part]
        if to_file or len(parts) > 1:
            body = body.strip("\n") + "\n"
        row["prompt_sha256"] = hashlib.sha256(body.encode("utf-8")).hexdigest()
        if not any(all(previous.get(key) == value for key, value in row.items()) for previous in rows):
            rows.append(row)
            changed = True
    if changed:
        ws.all["specialty_handoffs"] = json.dumps(rows, separators=(",", ":"))
        ws.save()


def judged(ws, status, evidence, *, revision=None, handoff=None, ticket=None):
    """Associate the conductor's observed result with the prompts for this dispatch."""
    if ws.get("phase") in ("build", "test", "ask"):
        role_events.returned(ws, rejected=status in ("rework", "unresolved"))
    if "specialty_handoffs" not in ws.all:
        return
    rows = json.loads(ws.all["specialty_handoffs"])
    key = handoff or handoff_id(ws)
    matching = [row for row in rows if row["handoff"] == key and row["lane"] == ws.lane
                and "outcome" not in row and (ticket is None or row["ticket"] == ticket)]
    if matching:
        result = {"status": status, "evidence": evidence,
                  "revision": revision or git.head(cwd=ws.folder)}
        for row in matching:
            row["outcome"] = result
        ws.all["specialty_handoffs"] = json.dumps(rows, separators=(",", ":"))


def after_reset(ws, kept):
    """Close unjudged dispatches before a ticket number or attempt can be reused."""
    history = ws.all.get("specialty_handoffs")
    if not history:
        return
    rows = json.loads(history)
    revision = git.head(cwd=ws.top)
    retained = handoff_id(ws) if ws.get("phase") == "test" and ws.get("test_base") else None
    for row in rows:
        if "outcome" not in row and row["handoff"] != retained:
            row["outcome"] = {"status": "reset", "revision": revision,
                              "evidence": "Run reset before the conductor recorded a result."}
    kept["specialty_handoffs"] = json.dumps(rows, separators=(",", ":"))
    if retained:
        kept["test_attempt"] = ws.num("test_attempt")
    kept["specialty_reset"] = int(ws.all.get("specialty_reset", 0)) + (0 if retained else 1)
