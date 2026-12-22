"""Shared engineering policy. Agents assess impact, the engine owns the phase and stop semantics."""

import hashlib
import json
from pathlib import Path
import re

from skywrights.infra import git, redaction
from skywrights.conductor import contract
from skywrights.conductor.errors import Stop
from skywrights.plan import commands, tickets
from skywrights.verify import floorguard

KEY = "engineering_decisions"
PHASE = {"planner": "planning", "plan-reviewer": "plan_review", "builder": "implementation", "reviewer": "review"}
PROMPT = (
    "Inspect existing code and project rules first. Prefer simple reuse and focused refactoring. Preserve behavior, "
    "checks and user work. PROCEED silently for local low-risk changes. INFORM for meaningful in-scope choices, "
    "including exact changes already authorized. DEFER optional debt and continue. Before any unapproved change to "
    "scope, architecture, compatibility, production dependencies or material risk, ASK the human. BLOCK only for a "
    "required prerequisite. Advice never grants permission. Preserve partial work.\n"
    'Before the status lines, report each discovery flush left as ENGINEERING: {"action":"inform","summary":"...",'
    '"reason":"..."} (short plain strings, no secrets). Use lowercase actions. For defer add "kind" of '
    '"recommendation" or "debt". For ask or block include "evidence". For ask also include "alternatives" '
    '(minimal, focused refactor or later), "impact" and "recommendation". With STATUS: blocked include exactly '
    "one ask or block report, then STATUS and EVIDENCE without a verdict or consultation. An inform report "
    "alone cannot explain a stop. If the worker cannot run a required check, use block and include the "
    "command and observed failure in the evidence field."
)
APPROVAL_PREFIX = "Engineering approval required."
APPROVAL = (APPROVAL_PREFIX + " Preserve this checkout. Review a revised plan in a clean worktree "
            "with skywrights run --plan <folder> --dry-run and explicitly approve its digest.")
BLOCKED = ("Engineering prerequisite missing. Preserve this checkout. Resolve the prerequisite and start "
           "a fresh verified run in a clean worktree.")
INVALID = "Invalid engineering report. Inspect the reply and preserve existing work."
_MARK = re.compile(r"^\s*ENGINEERING\s*:", re.I)
_IDENTIFIER = re.compile(r"(?i)\b(?:[a-f0-9]{16}|[a-f0-9]{32,})\b")


def marked(text):
    return any(_MARK.match(line) for line in contract._live(text))


def _unique(items):
    if len(dict(items)) != len(items):
        raise ValueError
    return dict(items)


def _item(line, phase):
    if not line.startswith("ENGINEERING: ") or len(line) > 4096:
        raise ValueError
    return _validate(json.loads(line.removeprefix("ENGINEERING: "), object_pairs_hook=_unique), phase)


def _validate(row, phase):
    if not isinstance(row, dict) or row.get("action") not in ("proceed", "inform", "defer", "ask", "block"):
        raise ValueError
    fields = {"action", "summary", "reason"}
    if row["action"] == "defer":
        fields.add("kind")
        if row.get("kind") not in ("recommendation", "debt"):
            raise ValueError
    if row["action"] in ("ask", "block"):
        fields.add("evidence")
    if row["action"] == "ask":
        fields.update(("alternatives", "impact", "recommendation"))
    if set(row) != fields:
        raise ValueError
    for key, value in row.items():
        if not isinstance(value, str) or not value.strip() or not value.isprintable() or len(value) > 400:
            raise ValueError
        row[key] = _IDENTIFIER.sub("[redacted]", redaction.text(" ".join(value.split())))
    return dict(row, phase=phase)


def reports(text, role):
    """An absent extension is legacy. Reject the whole set on any malformed line or conflicting ending."""
    lines = [line for line in contract._live(text) if line.strip()]
    found = [line for line in lines if _MARK.match(line)]
    if not found:
        return []
    try:
        if role not in PHASE or len(found) > 8:
            raise ValueError
        rows = [_item(line, PHASE[role]) for line in found]
        reply = contract.parse(text, role, strict=True)
        stops = [r for r in rows if r["action"] in ("ask", "block")]
        statuses = [line for line in lines if line.startswith("STATUS:")]
        endings = [line for line in lines if line.startswith(("REVIEW:", "PLAN:", "PLAN-REVIEW:", "ANSWER:", "ASK:"))]
        if (len(statuses) != 1 or not reply.evidence or statuses[0].strip() != "STATUS: " + str(reply.status)
                or len({r["summary"] for r in rows}) != len(rows)):
            raise ValueError
        if stops:
            if len(stops) != 1 or reply.status != "blocked" or endings:
                raise ValueError
        elif (reply.problem or reply.status not in ("done", "fail")
              or endings != ([reply.legacy.text] if reply.legacy else [])
              or (endings and endings[0] != lines[-1])):
            raise ValueError
        return rows
    except (ValueError, RecursionError):
        raise ValueError(INVALID) from None


def completed_negative(text):
    """Return the completed form of a negative report missing only its final verdict line."""
    from skywrights.conductor.policy.review import FINDING

    if not marked(text) or not any((finding := FINDING.match(line)) and
                                   finding.group(1).lower() in ("major", "blocker")
                                   for line in contract._live(text)):
        return None
    complete = text + ("" if text.endswith("\n") else "\n") + "REVIEW: FAIL"
    if contract.review_problem(complete):
        return None
    try:
        rows = reports(complete, "reviewer")
    except ValueError:
        return None
    return complete if any(row["action"] == "inform" for row in rows) else None


def merge(result, rows):
    if not isinstance(rows, list):
        raise ValueError(INVALID)
    for row in rows:
        if not isinstance(row, dict) or row.get("phase") not in PHASE.values():
            raise ValueError(INVALID)
        data = row.copy()
        phase = data.pop("phase")
        try:
            row = _validate(data, phase)
        except ValueError:
            raise ValueError(INVALID) from None
        records = result.setdefault(KEY, [])
        if row not in records:
            records.append(row)


def pending(rows):
    return next((r for action in ("block", "ask") for r in rows if r["action"] == action), None)


def saved(data):
    result = {KEY: []}
    merge(result, json.loads(data.get(KEY, "[]")))
    return result[KEY]


def acceptance_key(plan):
    folder = Path(plan) / "acceptance"
    entries = []
    for path in [folder, *sorted(folder.rglob("*"))]:
        if path.is_symlink():
            raise ValueError("cannot verify linked acceptance inputs")
        if path.is_file() and "__pycache__" not in path.parts:
            entries.append((path.relative_to(folder).as_posix(), commands.digest(path)))
    return hashlib.sha256(json.dumps(entries).encode()).hexdigest()


def redirected(path):
    """Check links inside the checkout, allowing aliases above it such as macOS /var."""
    if ".." in path.parts:
        return True
    path = path.absolute()
    for item in (path, *path.parents):
        if item.is_symlink() or getattr(item, "is_junction", lambda: False)():
            return True
        if (item / ".git").exists():
            break
    return False


def plan_key(plan, *, repair=False, exclude=(), approved=None):
    """Hold the approved inputs stable while allowing normal Status, Answer and follow-up writes. `approved` maps a
    ticket file name to the approved part it had before an amendment revised it."""
    plan = Path(plan)
    config = commands.resolve(plan)
    paths = [config, plan / "spec.md", plan / "flow.json"]
    folder = tickets.ticket_folder(plan)
    if not folder.is_relative_to(plan) or any(redirected(p) for p in [folder, *paths]):
        raise ValueError("cannot verify redirected plan inputs")
    if config.is_file():
        source = commands.read(config).value("Requirements").strip()
        if source:
            path = Path(source)
            if path.anchor or ".." in path.parts or redirected(path):
                raise ValueError("invalid Requirements path")
            paths.append(path)
    entries = [(p.name, commands.digest(p) if p.is_file() else None) for p in paths]
    entries.append((folder.relative_to(plan).as_posix(), config.parent == plan))
    for name in tickets.ticket_files(folder):
        if tickets.number(name) in exclude:
            continue
        p = Path(name)
        if p.is_symlink():
            raise ValueError("cannot verify linked ticket")
        text = p.read_text(encoding="utf-8")
        frozen = (approved or {}).get(p.name)
        entries.append((p.name, floorguard.frozen(text) if frozen is None else frozen,
                        tickets.status_of_text(text) if repair else None))
    if repair:
        entries.append(acceptance_key(plan))
    return hashlib.sha256(json.dumps(entries).encode()).hexdigest()


def repair_waits(c):
    """A plan repair is pending for the ticket the run stopped on, so an amendment may revise the plan mid-ticket."""
    return bool(c.all.get("repair_sha") and c.all.get("repair_num") == c.all.get("num")
                and c.all.get("phase") in ("build", "ask"))


def check_plan(c, *, start=False):
    guard(c.all)
    if c.all.get("delivery_id"):
        binding = c.state_file.with_name("layout-" + c.feature + ".json")
        if not binding.is_file() or binding.is_symlink():
            raise Stop("restore the approved delivery checkpoint")
        layout = json.loads(binding.read_text(encoding="utf-8"))
        if layout.get("delivery_id") != c.all["delivery_id"]:
            raise Stop("delivery ID changed")
        if layout.get("approval_digest") != c.all.get("delivery_digest"):
            added = layout.get("added_tickets", [])
            revised = layout.get("revised_tickets", [])
            if (not (added or revised) or layout.get("parent_digest") != c.all.get("delivery_digest")
                    or layout.get("amendment_head") != git.head()
                    or layout["obligations"].get("repair_reviews") != c.all.get("review_repairs", "").split()
                    or (c.all.get("phase") and not repair_waits(c)) or c.all.get("review_conflict")
                    or plan_key(c.plan, exclude=added, approved=layout.get("revised_from")) != c.all["approved_inputs"]
                    or plan_key(c.plan) != layout["approved_inputs"]):
                raise Stop("restore the exact approved amendment at a ticket boundary")
            from skywrights.conductor import specialty_plan
            specialty_plan.pin(c)
            c.all.update(approved_inputs=layout["approved_inputs"], delivery_digest=layout["approval_digest"])
            for key in ("completion_head", "completion_verified", "delivery_review_head", "accept_sha", "limit"):
                c.all.pop(key, None)
            c.all.pop("pending_fix", None)
            c.log("AMEND " + " ".join(added + revised))
            c.save()
        if c.all.get("pending_fix"):
            raise Stop(APPROVAL + " Commit an open repair ticket and review it with --resume --amend.")
    if start and "approved_inputs" not in c.all:
        binding = c.state_file.with_name("layout-" + c.feature + ".json")
        if binding.is_file():
            saved_layout = json.loads(binding.read_text(encoding="utf-8"))
            if "approved_inputs" in saved_layout:
                if saved_layout.get("delivery_id"):
                    c.all.update(delivery_id=saved_layout["delivery_id"],
                                 delivery_digest=saved_layout["approval_digest"],
                                 test_evidence=saved_layout["obligations"]["test_evidence"])
                if saved_layout.get("delivery_base"):
                    c.all["completion_base"] = saved_layout["delivery_base"]
                if saved_layout.get("obligations", {}).get("done_before"):
                    c.all["done_before"] = " ".join(saved_layout["obligations"]["done_before"])
                c.all["approved_inputs"] = saved_layout["approved_inputs"]
                c.all["approved_acceptance"] = saved_layout["approved_acceptance"]
                result = {KEY: saved(c.all)}
                merge(result, saved_layout.get(KEY, []))
                if result[KEY]:
                    c.all[KEY] = json.dumps(result[KEY])
                    guard(c.all)
    if "approved_inputs" not in c.all:
        return
    if (c.all["approved_inputs"] != plan_key(c.plan) or
            (c.all.get("phase") != "test" and c.all.get("approved_acceptance") != acceptance_key(c.plan))):
        raise Stop(APPROVAL + " Approved plan inputs changed. Restore them or review a new plan.")
    if start:
        c.all.setdefault("approved_gate_every", str(c.settings.gate_every))
    cadence = c.all.get("approved_gate_every")
    if cadence is not None and cadence != str(c.settings.gate_every):
        raise Stop(APPROVAL + " Restore the approved gate cadence before continuing.")


def guard(data):
    if data.get("engineering_error"):
        raise Stop(INVALID)
    stop = pending(saved(data))
    if stop:
        raise Stop(APPROVAL if stop["action"] == "ask" else BLOCKED)


def record(ws, parts, role):
    """Save through the conductor so a retry or handoff cannot skip a stop, even for a paired review."""
    guard(ws.all)
    try:
        rows = [item for part in parts for item in reports(part, role)]
    except ValueError:
        ws.all["engineering_error"] = "1"
        ws.save()
        raise Stop(INVALID)
    if not rows:
        return
    result = {KEY: saved(ws.all)}
    merge(result, rows)
    ws.all[KEY] = json.dumps(result[KEY], separators=(",", ":"))
    ws.save()
    guard(ws.all)
