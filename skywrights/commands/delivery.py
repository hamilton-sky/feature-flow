"""Delivery identity, approval history and the commit-bound CI verdict."""

import hashlib
import json
import os
from pathlib import Path
import re
from datetime import datetime, timezone
from uuid import uuid4

from skywrights.commands import drive_result, drive_spawn, retro_events
from skywrights.conductor import review_history, settings
from skywrights.conductor.errors import Stop
from skywrights.conductor.policy import engineering
from skywrights.infra import envvars, exits, git, redaction, state
from skywrights.plan import tickets
from skywrights.verify import direct as direct_checks, floorguard


class CheckpointError(ValueError):
    """An incomplete restore must not append to or overwrite the damaged delivery."""


def path(top, feature):
    return top / state.STATE_DIR / ("delivery-%s.json" % feature)


def origin(saved, approval=None):
    """The revision a delivery started from: the first approval's, or the one a reset carried over."""
    approvals = saved.get("approvals") or []
    return saved.get("carried_base") or (approvals[0] if approvals else approval)["reviewed_revision"]


def retire(top, feature):
    """After `reset`: move the managed delivery's records into reset-<feature>-<time>/ in the state folder, so the plan
    can be approved and run again from its tickets as they stand. Nothing is deleted; publish needs the old records."""
    folder = top / state.STATE_DIR
    names = ["delivery-%s.json", "layout-%s.json", "result-%s.json", "session-%s", "handoff-%s.md"]
    found = [folder / (name % feature) for name in names if (folder / (name % feature)).is_file()]
    try:
        old = read(top, feature) or {}
    except ValueError:
        old = {}
    run = state.state_path(folder, feature)
    kept = state.load(run) if run.is_file() else {}
    own = ("delivery_id", "delivery_digest", "test_evidence", "approved_inputs", "approved_acceptance", "approved_gate_every",
           "completion_base", engineering.KEY, "engineering_error")
    if any(key in kept for key in own):  # what `reset` kept of the old approval would bind the next one
        state.save(run, {k: v for k, v in kept.items() if k not in own})
    if not found:
        return None
    # The next approval starts from the same revision, so its review still covers the work built before the reset.
    fresh = initialized(feature)
    if old.get("approvals") or old.get("carried_base"):
        fresh["carried_base"] = origin(old)
    vault = folder / ("reset-%s-%s" % (feature, datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")))
    vault.mkdir(mode=0o700)
    for item in found:
        item.replace(vault / item.name)
    drive_result.write_json(path(top, feature), fresh)
    return vault


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def _sha(value):
    return isinstance(value, str) and bool(re.fullmatch("[a-f0-9]{40}|[a-f0-9]{64}", value))


def read(top, feature):
    target = path(top.resolve(), feature)
    if target.is_symlink() or target.parent.resolve() != target.parent:
        raise ValueError("delivery record must be a regular file in the checkout state directory")
    if not target.exists():
        return None
    if not target.is_file():
        raise ValueError("delivery record must be a regular file")
    saved = json.loads(target.read_text(encoding="utf-8"))
    if (not isinstance(saved, dict) or saved.get("schema") != 1 or saved.get("feature") != feature
            or not isinstance(saved.get("delivery_id"), str) or not re.fullmatch("[0-9a-f]{32}", saved["delivery_id"])
            or not isinstance(saved.get("attempts"), list) or not isinstance(saved.get("approvals", []), list)):
        raise ValueError("invalid delivery record")
    previous = {}
    for row in saved.get("approvals", []):
        if (not isinstance(row, dict) or not _sha(row.get("reviewed_revision"))
                or not isinstance(row.get("approved_scope"), list) or not row["approved_scope"]
                or not all(isinstance(n, str) and n.isdigit() for n in row["approved_scope"])
                or len(set(row["approved_scope"])) != len(row["approved_scope"])
                or not set(previous.get("approved_scope", [])) <= set(row["approved_scope"])
                or not _sha(row.get("plan_digest"))
                or (previous and row.get("execution_policy") != previous["execution_policy"])
                or not isinstance(row.get("execution_policy"), dict) or not isinstance(row.get("obligations"), dict)
                or not isinstance(row["obligations"].get("parked"), list)
                or not all(n in row["approved_scope"] for n in row["obligations"]["parked"])
                or row["obligations"].get("test_evidence") not in ("required", "exit")
                or row["obligations"].get("whole_delivery_review") is not True
                or not _sha(row.get("approved_inputs")) or not _sha(row.get("approved_acceptance"))
                or row.get("parent_digest") != previous.get("approval_digest")
                or row.get("approval_digest") != digest({k: v for k, v in row.items() if k != "approval_digest"})):
            raise ValueError("invalid delivery approval. Restore the complete approved checkpoint")
        previous = row
    attempts = saved["attempts"]
    if (any(not isinstance(a, dict) or type(a.get("attempt")) is not int or a["attempt"] != i
            or not isinstance(a.get("outcome"), dict) or not isinstance(a["outcome"].get("status"), str)
            or type(a["outcome"].get("exit_code")) is not int
            or "revision" not in a["outcome"]
            or (a["outcome"]["revision"] is not None and not _sha(a["outcome"]["revision"]))
            for i, a in enumerate(attempts, 1)) or saved.get("latest") != (attempts[-1] if attempts else None)):
        raise ValueError("invalid delivery attempt history")
    return saved


def initialized(feature):
    return {"schema": 1, "feature": feature, "delivery_id": uuid4().hex, "attempts": []}


def preview(result, folder, doc, revision, plan_digest, parent=None):
    paths = tickets.ticket_files(tickets.ticket_folder(folder))
    scope = [tickets.number(p) for p in paths]
    if not scope or not all(n.isdigit() for n in scope) or len(scope) != len(set(scope)):
        raise ValueError("expected a nonempty, unique ticket inventory")
    mode = result["selected_route"]
    # Resolve overrides using the same mode code as the conductor, including
    # in a private draft folder. Never modify the launcher's real environment.
    env = dict(os.environ)
    envvars.put("dir", str(folder.parent), env)
    try:
        effective = settings.Settings.load(folder.name, env)
    except Stop as err:
        raise ValueError(str(err)) from err
    if not effective.gate_on:
        raise ValueError("an approved delivery needs verification enabled")
    if mode == "careful" and (not effective.base_gate or effective.reviewers != 2
                              or envvars.get("fast", environ=env) == "1" or envvars.get("gate_full", environ=env) != "1"):
        raise ValueError("Careful needs the base gate, full checks and two reviewers. Remove conflicting overrides.")
    evidence = result["execution_mode"] == "ci" or doc.value("Test evidence").strip() == "required"
    obligations = dict(
        route=mode, lanes=1, test_evidence="required" if evidence else "exit",
        checks=[name for name in ("Build", "Test", "Quick", "Typecheck", "Lint", "Security") if doc.value(name)],
        path_checks=[pattern for pattern, _ in doc.checks],
        acceptance=bool(doc.value("Acceptance").strip()),
        criteria=doc.value("Acceptance criteria").replace(",", " ").split(),
        existing_criteria=doc.value("Acceptance existing").replace(",", " ").split(),
        base_gate=effective.base_gate, gate_every=effective.gate_every,
        reviewers=effective.reviewers, whole_delivery_review=True,
        review=effective.review, fast=envvars.get("fast", environ=env) == "1",
        gate_full=envvars.get("gate_full", environ=env) == "1", gate_timeout=effective.gate_timeout,
        max_retries=effective.max_retries, max_review_rounds=effective.max_rounds,
        tickets_per_session=effective.session_limit("agent" if result["execution_mode"] == "ci" else "person"),
        repair_reviews=result.get("repair_reviews", []),
        parked=[tickets.number(p) for p in paths if tickets.status(p) in ("parked", "wontfix")],
        # Tickets the reviewed plan already shows resolved are earlier work this delivery does not build again.
        done_before=(result["obligations"].get("done_before", []) if parent else
                     [tickets.number(p) for p in paths if tickets.status(p) in tickets.DONE]),
    )
    approval = dict(reviewed_revision=revision, plan_digest=plan_digest, approved_scope=scope,
                    execution_policy=result["execution_policy"], obligations=obligations,
                    approved_inputs=engineering.plan_key(folder), approved_acceptance=engineering.acceptance_key(folder),
                    parent_digest=parent)
    if parent and result.get("revised_tickets"):
        approval.update(revised_tickets=result["revised_tickets"], revised_from=result.pop("revised_from"))
    approval["approval_digest"] = digest(approval)
    result.update(reviewed_revision=revision, approval_digest=approval["approval_digest"],
                  approved_scope=scope, obligations=obligations)
    return approval


def approve(top, result, approval, layout):
    """Save the same approved policy in the delivery history and the driver binding."""
    feature = result["feature"]
    saved = read(top, feature) or initialized(feature)
    approvals = saved.setdefault("approvals", [])
    previous = approvals[-1] if approvals else {}
    baseline = origin(saved, approval)
    if not git.is_ancestor(baseline, approval["reviewed_revision"], cwd=top):
        raise ValueError("restore the original delivery history")
    if previous != approval:
        if previous.get("approval_digest") != approval["parent_digest"]:
            raise ValueError("use a reviewed amendment to continue an approved delivery")
        approvals.append(approval)
    result.update(delivery_id=saved["delivery_id"], delivery_base=baseline)
    binding = dict(layout, execution_mode=result["execution_mode"], model_binding=result["execution_policy"]["models"],
                   delivery_id=saved["delivery_id"], delivery_base=baseline,
                   engineering_decisions=result.get(engineering.KEY, []), **approval)
    if approval["parent_digest"]:
        binding.update(added_tickets=result["added_tickets"], amendment_head=approval["reviewed_revision"])
    drive_result.write_json(path(top, feature), saved)
    try:
        drive_result.write_json(top / state.STATE_DIR / ("layout-" + feature + ".json"), binding)
    except OSError:
        # The atomic binding replacement failed. Keep the prior approval usable
        # for a clean retry without claiming that the amendment was applied.
        if previous != approval:
            approvals.pop()
            try:
                drive_result.write_json(path(top, feature), saved)
            except OSError as err:
                raise CheckpointError("restore the prior approval and layout from the same checkpoint") from err
        raise


def checkpoint(top, feature, *, starting=False):
    """Validate one managed checkpoint before any worker, including on portable recovery."""
    try:
        return _checkpoint(top, feature, starting=starting)
    except (OSError, ValueError, RuntimeError, TypeError, KeyError) as err:
        raise CheckpointError(str(err)) from err


def _checkpoint(top, feature, *, starting):
    folder = top.resolve() / state.STATE_DIR
    run = state.load(state.state_path(folder, feature))
    target = folder / ("layout-" + feature + ".json")
    saved = read(top, feature)
    if target.is_symlink():
        raise ValueError("refusing linked approval binding")
    layout = json.loads(target.read_text(encoding="utf-8")) if target.is_file() else {}
    if not isinstance(layout, dict):
        raise ValueError("invalid saved layout")
    approvals = (saved or {}).get("approvals", [])
    if not (approvals or "approved_inputs" in run or "approved_inputs" in layout or "delivery_id" in run):
        return None
    if not layout or not approvals:
        raise ValueError("restore the original layout and delivery record for this approved session")
    approved = approvals[-1]
    base = origin(saved)
    policy = approved["execution_policy"]
    if (not isinstance(layout.get("plan"), str) or not isinstance(layout.get("tickets"), str)
            or any(layout.get(k) != v for k, v in approved.items())
            or layout.get("delivery_id") != saved["delivery_id"] or layout.get("delivery_base") != base
            or layout.get("execution_mode") != policy.get("execution_mode")
            or layout.get("model_binding") != policy.get("models")
            or not git.is_ancestor(base, approved["reviewed_revision"], cwd=top)
            or not git.is_ancestor(approved["reviewed_revision"], "HEAD", cwd=top)):
        raise ValueError("delivery approval does not match the restored layout or history")
    if len(approvals) > 1:
        previous = approvals[-2]
        added = [n for n in approved["approved_scope"] if n not in previous["approved_scope"]]
        if layout.get("added_tickets") != added or layout.get("amendment_head") != approved["reviewed_revision"]:
            raise ValueError("restore the original amendment and ticket inventory")
    for key in run.get("review_repairs", "").split():
        review_history.read(folder, feature, key)
    if starting and not run.get("delivery_id"):  # a new run, or one `reset` left with no delivery bound to it
        return layout
    prior = approvals[-2] if len(approvals) > 1 and run.get("delivery_digest") == approved["parent_digest"] else approved
    if (run.get("delivery_id") != saved["delivery_id"] or run.get("completion_base") != base
            or run.get("delivery_digest") != prior["approval_digest"]
            or run.get("approved_inputs") != prior["approved_inputs"]
            or run.get("test_evidence") != prior["obligations"].get("test_evidence")):
        raise ValueError("restore matching delivery, layout and conductor state")
    return layout


def restore_handoff(top, feature):
    """A restored driver's handoff and attempt history must describe the same wake."""
    try:
        _restore_handoff(top, feature)
    except (OSError, ValueError, RuntimeError, TypeError, KeyError) as err:
        raise CheckpointError(str(err)) from err


def _restore_handoff(top, feature):
    top = Path(top).resolve()
    folder = top / state.STATE_DIR
    saved = read(top, feature)
    if not saved or not saved.get("approvals"):
        return
    drive_spawn.check_dispatch(folder, feature, saved)
    last = next((a for a in reversed(saved["attempts"]) if a.get("event_digest")), None)
    target = drive_result.path(folder, feature)
    if target.is_symlink() or (last and not target.is_file()):
        raise ValueError("restore the original driver result with the delivery checkpoint")
    if not target.is_file():
        return
    wake = json.loads(target.read_text(encoding="utf-8"))
    if not isinstance(wake, dict) or wake.get("feature") != feature:
        raise ValueError("invalid driver handoff")
    if wake.get("pending_delivery") is True and wake.get("exit_code") != 0:
        # The driver returned before the compatibility result could be written.
        # A pending handoff never authorizes publication.
        if not last or last["outcome"].get("reason") == "publication_failed":
            return
        raise ValueError("interrupted driver handoff. Reconcile the checkpoint before resuming")
    if (not last or wake.get("delivery_id") != saved["delivery_id"] or wake.get("attempt") != last["attempt"]
            or wake.get("outcome") != last["outcome"] or wake.get("exit_code") != last["outcome"]["exit_code"]
            or any(wake.get(key) != last.get(key) for key in ("event_digest", "event_cutoff", "approval_digest"))
            or retro_events.event_evidence(folder, feature)[1]["event_digest"] != last["event_digest"]):
        raise ValueError("restore the driver result, event log and delivery record from the same attempt")


def amendment(top, folder, result, binding):
    """Between assignments a reviewed amendment may add open tickets and revise approved tickets not built yet."""
    feature = result["feature"]
    run = state.load(state.state_path(top / state.STATE_DIR, feature))
    # A plan repair the person accepts revises the plan around the ticket it stopped on, mid-ticket.
    repairing = bool(run.get("repair_sha") and run.get("repair_num") == run.get("num")
                     and run.get("phase") in ("build", "ask"))
    if ((run.get("phase") and not repairing) or run.get("review_conflict") or run.get("review_correction")
            or (top / state.STATE_DIR / ("spawn-" + feature + ".json")).exists()
            or not direct_checks.clean(top) or run.get("delivery_digest") != binding["approval_digest"]):
        raise ValueError("amend only at a clean ticket boundary without pending assignments")
    previous = set(binding["approved_scope"])
    paths = tickets.ticket_files(tickets.ticket_folder(folder))
    saved = read(top, feature)
    last = next((a for a in reversed(saved["attempts"]) if a.get("event_digest")), None)
    before = run["repair_sha"] if repairing else last["outcome"]["revision"] if last else None
    if not before or not git.is_ancestor(before, "HEAD", cwd=top):
        raise ValueError("commit only the new or revised ticket files after the last driver checkpoint")
    changed = set(git.changed_paths(before, "HEAD", cwd=top))
    rel = {p: Path(p).relative_to(top).as_posix() for p in paths}
    added = [p for p in paths if tickets.number(p) not in previous]
    revised = [p for p in paths if tickets.number(p) in previous and rel[p] in changed]
    built = {k.split(".", 1)[1] for k in run if k.startswith("ticket_pass.")}
    numbers = [tickets.number(p) for p in added]
    amended = numbers + [tickets.number(p) for p in revised]
    # The approved part of a revised ticket as it was approved, so every other input must be unchanged.
    approved = {Path(p).name: floorguard.frozen(git.show_text(binding["reviewed_revision"] + ":" + rel[p], top))
                for p in revised}
    if (not amended or any(tickets.status(p) != "open" for p in added + revised)
            or any(tickets.number(p) in built for p in revised)
            or engineering.plan_key(folder, exclude=numbers, approved=approved) != binding["approved_inputs"]
            or engineering.acceptance_key(folder) != run.get("approved_acceptance")):
        raise ValueError("amendments may add open tickets and revise open tickets not built yet only. "
                         "Restore built tickets, checks and spec")
    if changed != {rel[p] for p in added + revised}:
        raise ValueError("commit only the new or revised ticket files after the last driver checkpoint")
    result.update(added_tickets=numbers, revised_tickets=amended[len(numbers):], revised_from=approved,
                  parent_digest=binding["approval_digest"], repair_reviews=run.get("review_repairs", "").split())
    return binding["approval_digest"]


def proof(top, result, run, head):
    binding = checkpoint(top, result["feature"])
    if (not binding or result.get("approval_digest") != binding["approval_digest"]
            or binding["approval_digest"] != run.get("delivery_digest")
            or result.get("delivery_id") != binding["delivery_id"]):
        return False
    plan = drive_result.plan_folder(top, result["feature"], os.environ)
    if (plan.relative_to(top).as_posix() != binding["plan"]
            or Path(envvars.get("tickets") or "tasks").as_posix() != binding["tickets"]
            or engineering.plan_key(plan) != binding["approved_inputs"]
            or engineering.acceptance_key(plan) != run.get("approved_acceptance")):
        return False
    events = retro_events.evidence(top / state.STATE_DIR, result["feature"])
    if not events["event_cutoff"] or any(events.get(k) != result.get(k) for k in events):
        return False
    rules = binding["obligations"]
    before = set(rules.get("done_before", []))  # earlier work: its evidence, if a reset run kept it, is optional
    required = set(binding["approved_scope"]) - set(rules["parked"]) - before
    passed = {k.split(".", 1)[1]: v for k, v in run.items() if k.startswith("ticket_pass.")}
    verified = bool(head and run.get("completion_head") == result.get("revision") == head
                    and run.get("completion_verified") and set(passed) - before == required
                    and all(_sha(sha) and git.is_ancestor(sha, head, cwd=top) for sha in passed.values()))
    acceptance = run.get("accept_sha") == head if rules["acceptance"] else None
    reviewed = bool(run.get("delivery_review_head") == head and not any(run.get(k) for k in
                    ("review_conflict", "review_correction", "pending_fix", "review_repairs", "deferred", "reviewed", "phase", "engineering_error")))
    result["evidence"] = dict(tickets=passed, verified=verified, acceptance=acceptance, reviewed=reviewed,
                              review_base=binding["delivery_base"], revision=head)
    return verified and acceptance is not False and reviewed


def confirmed(folder, feature, saved):
    """The compatibility result must have left the internal handoff phase."""
    raw = drive_result.path(folder, feature)
    if not raw.is_file() or raw.is_symlink():
        return False
    wake = json.loads(raw.read_text(encoding="utf-8"))
    attempt = saved["latest"]
    return (isinstance(wake, dict) and not wake.get("pending_delivery") and wake.get("reason") == "done"
            and wake.get("feature") == feature and wake.get("feature_accepted") is True
            and wake.get("status") == "completed" and wake.get("revision") == attempt["outcome"]["revision"]
            and wake.get("exit_code") == 0 and wake.get("delivery_id") == saved["delivery_id"]
            and wake.get("attempt") == attempt["attempt"] and wake.get("outcome") == attempt["outcome"]
            and all(wake.get(k) == attempt.get(k) for k in ("approval_digest", "approved_scope", "event_digest",
                                                          "event_cutoff", "evidence")))


def current_success(top, feature, saved):
    """Use the same commit and receipt checks in Retro and the publication job."""
    attempt = (saved or {}).get("latest") or {}
    outcome = attempt.get("outcome", {})
    head = outcome.get("revision")
    if (not head or outcome.get("status") != "completed" or outcome.get("exit_code") != 0
            or outcome.get("execution_completed") is not True or outcome.get("verification") != "passed"
            or git.commit_sha("HEAD", cwd=top) != head or not direct_checks.clean(top)):
        return False
    if attempt.get("strategy") == "direct":
        binding = saved.get("direct_binding")
        checks = attempt.get("verification")
        scope = attempt.get("scope")
        base = attempt.get("base")
        if (not isinstance(binding, dict) or saved.get("approvals") or not _sha(base)
                or not isinstance(scope, list) or not scope or not all(isinstance(p, str) for p in scope)
                or any(attempt.get(k) != binding.get(k) for k in ("scope", "base", "execution_mode"))
                or binding.get("plan_root") != drive_result.plan_folder(top, feature, os.environ).parent.relative_to(top).as_posix()
                or outcome.get("scoped_success") is not True or outcome.get("delivery_accepted") is not None
                or not isinstance(checks, dict) or type(checks.get("passed")) is not int or checks["passed"] <= 0
                or checks.get("failed") != 0 or checks.get("inconclusive") or not git.is_ancestor(base, head, cwd=top)):
            return False
        paths = git.changed_paths(base, head, cwd=top)
        return bool(paths) and set(paths).issubset(scope)
    if (attempt.get("strategy") != "planned" or outcome.get("delivery_accepted") is not True
            or outcome.get("review") != "approved" or not saved.get("approvals")):
        return False
    approval = saved["approvals"][-1]
    folder = top / state.STATE_DIR
    if (attempt.get("approval_digest") != approval["approval_digest"]
            or attempt.get("approved_scope") != approval["approved_scope"]
            or attempt.get("delivery_base") != origin(saved)
            or attempt.get("obligations") != approval["obligations"]
            or attempt.get("execution_mode") != approval["execution_policy"]["execution_mode"]
            or outcome.get("acceptance") != ("passed" if approval["obligations"]["acceptance"] else "not_applicable")
            or not confirmed(folder, feature, saved)):
        return False
    run = state.load(state.state_path(folder, feature))
    check = dict(attempt, feature=feature, revision=head, delivery_id=saved["delivery_id"])
    return proof(top, check, run, head) and check["evidence"] == attempt.get("evidence")


def decide(top, result, code):
    status = result["status"]
    planned = result.get("strategy") == "planned"
    direct = result.get("strategy") == "direct"
    head = git.commit_sha("HEAD", cwd=top)
    run = state.load(state.state_path(top / state.STATE_DIR, result["feature"])) if planned else {}
    executed = status == "completed"
    verified = False
    if executed:
        if planned:
            verified = proof(top, result, run, head)
        elif direct:
            verified = bool(head and result.get("head") == head and result.get("verification", {}).get("passed"))
        clean = direct_checks.clean(top) if direct else git.is_clean(cwd=top)
        if code or not verified or not clean:
            status, code, verified = "blocked", exits.STOP, False
            result.update(status=status, reason="Missing or stale delivery evidence", terminal_reason="stale_evidence")
    reason = result.get("terminal_reason", status)
    review = "not_applicable"
    if planned:
        review = "approved" if verified else "blocked" if run.get("review_conflict") or run.get("review_repairs") or reason in (
            "review_limit", "story_review_limit", "review_reply_conflict") else "pending"
    evidence = result.get("evidence", {})
    verification = "passed" if verified or evidence.get("verified") else "incomplete"
    if reason in ("verification_failed", "failed") or result.get("verification", {}).get("failed"):
        verification = "failed"
    if reason == "acceptance_inconclusive" or result.get("verification", {}).get("inconclusive"):
        verification = "inconclusive"
    acceptance = "not_applicable"
    if planned and result.get("obligations", {}).get("acceptance"):
        acceptance = "passed" if evidence.get("acceptance") else "pending"
        if reason in ("acceptance_failed", "acceptance_inconclusive"):
            acceptance = reason.removeprefix("acceptance_")
    if status != "completed":
        owner = "runner" if status in ("waiting", "paused") else "maintainer"
        if run.get("pending_fix"):
            result["next_action"] = dict(action="Review the findings, commit an open repair ticket and preview --amend.",
                                         evidence="review-history/%s/%s.md" % (result["feature"], run["pending_fix"]))
        action = result.setdefault("next_action", dict(action=result["reason"], evidence="run result"))
        action["owner"] = owner
    result["outcome"] = dict(status=status, exit_code=code, revision=head, phase=run.get("phase") or None,
                             reason=reason, execution_completed=executed, verification=verification, review=review, acceptance=acceptance,
                             delivery_accepted=verified if planned else None, scoped_success=verified if direct else None)
    if planned:
        result["feature_accepted"] = verified
    result["exit_code"] = code
    return code


def record(top, result, token=None, *, publication_failed=False):
    feature = result["feature"]
    saved = read(top, feature)
    if not saved and result["operation"] == "resume":
        raise ValueError("restore the original delivery record before resuming")
    saved = saved or initialized(feature)
    if result.get("delivery_id", saved["delivery_id"]) != saved["delivery_id"]:
        raise ValueError("delivery changed during the run")
    if publication_failed:
        if not saved["attempts"] or result.get("attempt") != len(saved["attempts"]):
            raise ValueError("cannot correct a different delivery attempt")
        saved["attempts"].pop()
    result.update(delivery_id=saved["delivery_id"], attempt=len(saved["attempts"]) + 1)
    keys = ("attempt", "operation", "strategy", "selected_route", "execution_mode", "reviewed_revision",
            "approval_digest", "execution_policy", "base", "scope", "resolved", "verification", "outcome",
            "terminal_reason", "reason", "next_action", "event_digest", "event_cutoff", "approved_scope",
            "delivery_base", "obligations", "evidence", "added_tickets", "parent_digest", "dispatch_digest")
    attempt = redaction.public({key: result[key] for key in keys if key in result}, token)
    saved["attempts"].append(attempt)
    saved["latest"] = attempt
    drive_result.write_json(path(top, feature), saved)
