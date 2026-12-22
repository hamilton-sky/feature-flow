"""Select a route, hand off approved plans to the one run loop, or verify a scoped direct edit."""

import argparse
import contextlib
import json
import os
from pathlib import Path
import sys
import time

from skywrights.infra import envvars, exits, redaction
from skywrights.commands import delivery, delivery_report, drive_spawn
from skywrights.commands import decisions, run_loop, drive_result, drive_session, stop_policy, model_metrics, model_policy, preflight, retro, routing, run_planning
from skywrights.commands.run_agents import Agents, Stop, check_pending
from skywrights.conductor.policy import engineering
from skywrights.conductor import modefit, settings
from skywrights.infra import git, plan_lock, proc, state
from skywrights.plan import commands, proof
from skywrights.plan import routing as plan_routing
from skywrights.verify import checks, direct


def options(argv):
    parser = argparse.ArgumentParser(prog="skywrights run", allow_abbrev=False)
    source = parser.add_mutually_exclusive_group(required=True)
    for key in ("task", "ticket", "plan", "resume"):
        source.add_argument("--" + key)
    parser.add_argument("--feature", help="stable name for a task or ticket")
    parser.add_argument("--route", choices=plan_routing.ROUTES, default="auto")
    parser.add_argument("--scope", action="append", default=[], help="one repository-relative file, repeatable")
    parser.add_argument("--assessment", type=Path, help="routing facts supplied by a trusted orchestrator")
    parser.add_argument("--launcher")
    parser.add_argument("--approve", help="reviewed plan digest, including the project commands")
    parser.add_argument("--answer", metavar="TEXT", help="with --resume: answer the question the last run stopped on")
    parser.add_argument("--repair", action="store_true",
                        help="with --resume: the person's yes to the one plan repair the last run stopped on")
    parser.add_argument("--replan-prompt", action="store_true",
                        help="with --resume: print the planner's re-plan prompt (read-only, exit 0) and stop")
    parser.add_argument("--amend", action="store_true", help="review added open tickets with --resume")
    parser.add_argument("--dry-run", action="store_true", help="preview without writing or launching agents")
    parser.add_argument("--ci", "--non-interactive", action="store_true", default=drive_result.unattended(os.environ),
                        help="never prompt, return a structured status when a decision is required")
    parser.add_argument("--tickets-per-session", type=int, metavar="N",
                        help="hand off after N tickets in one session (an agent driver otherwise never hands off)")
    parser.add_argument("--private-diagnostics", metavar="DIR",
                        help="write unredacted diagnostics for the operator to DIR, outside the repository")
    for flag, text in (("plan-revisions", "allow the planner's bounded revisions"),
                       ("plan-checklist", "require the numbered plan review checklist"),
                       ("plan-docs-fix", "allow one read-only citation proposal when only check 10 fails"),
                       ("claude-structured", "ask Claude for structured replies")):
        parser.add_argument("--" + flag, action="store_true", help=text)
    args = parser.parse_args(argv)
    args.launcher = args.launcher or os.getenv("SKYWRIGHTS_LAUNCHER") or None
    return args


def finish(result, status, reason, code=0):
    result.update(status=status, reason=reason)
    return code


def verify_change(top, result, *, repair=False):
    checked = direct.verify(result["feature"], result["base"], result["scope"], cwd=top,
                            require_evidence=result["execution_mode"] == "ci")
    inconclusive = sum(bool(item.inconclusive) for item in checked.outcomes)
    passed = sum(item.code == 0 and not item.timed_out and not item.inconclusive for item in checked.outcomes)
    result.update(head=git.head(top), verification=dict(passed=passed, failed=len(checked.outcomes)-passed-inconclusive,
                                                      checks=[item.key for item in checked.outcomes]))
    if inconclusive:
        result["verification"]["inconclusive"] = inconclusive
    result["gate_seconds"] = result.get("gate_seconds", 0) + sum(item.seconds for item in checked.outcomes)
    if checked.ok:
        return None
    if inconclusive:
        reason = next(item.inconclusive for item in checked.outcomes if item.inconclusive)
        raise Stop("blocked", reason)
    if checked.code == 1 and repair:
        result["gate_failures"] = 1
        return checked.out[-3000:]
    if checked.code == 3:
        result.update(next_route="careful", escalations=1)
        raise Stop("escalation_required", checked.out[:500], exits.REPLAN)
    if checked.code == 1:
        result["gate_failures"] = result.get("gate_failures", 0) + 1
        raise Stop("failed", "verification failed, inspect the gate log")
    raise Stop("blocked", checked.out[:500])


def direct_binding(top, feature, mode, base, scope):
    plan = drive_result.plan_folder(top, feature, os.environ)
    return dict(base=base, scope=scope, execution_mode=mode, plan_root=plan.parent.relative_to(top).as_posix())


def quick(top, args, result, agents, scope):
    config = commands.project(top)
    if not scope or not config.is_file():
        raise Stop("planning_required", "quick needs exact scope and committed .skywrights/commands.md")
    doc = commands.read(config)
    if not doc.value("Test").strip():
        raise Stop("blocked", "quick needs a Test fallback")
    base = git.head(top)
    if not direct.clean(top) or git.show_text(base + ":.skywrights/commands.md", top) != doc.text:
        raise Stop("blocked", "quick needs a clean baseline with tracked project commands")
    result.update(base=base, scope=scope)
    if args.dry_run:
        return finish(result, "preview", "eligible for direct verification")
    if not agents:
        raise Stop("planning_required", "configure a launcher to implement the scoped task")
    prompt = ("This is a direct single task, with no ticket file. Edit and commit only these files: "
              + json.dumps(scope) + ". Read .skywrights/commands.md and its Rules first. "
              "On success end with STATUS: done and EVIDENCE: <proof>.\n" + engineering.PROMPT)
    marker = state.state_dir(top) / ("direct-" + result["feature"] + ".json")
    saved = delivery.read(top, result["feature"])
    saved = saved or delivery.initialized(result["feature"])
    if saved.get("approvals"):
        raise Stop("blocked", "restore the original approved plan before resuming")
    result["delivery_id"] = saved["delivery_id"]
    saved["direct_binding"] = direct_binding(top, result["feature"], result["execution_mode"], base, scope)
    drive_result.write_json(delivery.path(top, result["feature"]), saved)
    with marker.open("x", encoding="utf-8") as handle:
        marker_data = dict(saved["direct_binding"], delivery_id=result["delivery_id"])
        json.dump(marker_data, handle)
    for attempt in range(2):
        if attempt:
            drive_result.write_json(marker, dict(marker_data, ready=False))
        result["repair_attempts"] = attempt
        try:
            agents.work("ticket-builder", prompt, "builder")
        except (Stop, OSError, ValueError, RuntimeError):
            if engineering.pending(result.get(engineering.KEY, [])):
                drive_result.write_json(marker, dict(marker_data, ready=False, engineering_decisions=result[engineering.KEY]))
            elif git.head(top) == base and direct.clean(top):
                marker.unlink()
            raise
        if engineering.KEY in result:
            marker_data[engineering.KEY] = result[engineering.KEY]
        drive_result.write_json(marker, dict(marker_data, ready=True))
        findings = verify_change(top, result, repair=attempt == 0)
        if findings is None:
            return finish(result, "completed", "verified the committed change")
        prompt += "\nRepair this failed check without changing its requirements:\n" + findings


def planned(top, args, result, folder, *, draft=False, resume=False, task=None):
    feature = result["feature"]
    if folder.is_symlink() or not folder.is_dir():
        raise Stop("blocked", "missing or invalid plan directory")
    mode = modefit.plan_mode(folder) or "legacy"
    result.update(selected_route=mode, strategy="planned", source="session" if resume else "plan")
    if args.route not in ("auto", mode):
        raise Stop("blocked", "a route override cannot replace the plan mode")
    binding = top / state.STATE_DIR / ("layout-" + feature + ".json")
    layout = routing.layout(folder)
    launcher = args.launcher or "claude"
    name = launcher.partition(":")[0]
    router = model_policy.for_feature(name, top, feature, os.environ, commands.optional(commands.resolve(folder)))
    result["model_policy"] = router.policy
    mode_key = result["execution_mode"]
    policy = stop_policy.execution_policy(mode_key, launcher, router, os.environ)
    result["execution_policy"] = policy
    if resume:
        saved = state.load(state.state_path(binding.parent, feature)).get("driver")
        if saved and saved != mode_key.driver:
            raise Stop("blocked", "resume with the original execution mode for driver " + saved)
        stored = delivery.checkpoint(top, feature)
        if not stored:
            raise Stop("blocked", "review a fresh plan, there is no managed session to resume")
        delivery.restore_handoff(top, feature)
        mode_key.require_match(stored["execution_mode"])
        engineering.merge(result, stored.get(engineering.KEY, []))
        if stored["model_binding"] != router.fingerprint():
            raise Stop("blocked", "restore the approved model policy, launcher and model assignments to resume")
        if stored["execution_policy"] != policy:
            raise Stop("approval_required", "Restore the approved execution policy before resuming.", exits.ASK_USER)
        if any(stored.get(key) != value for key, value in layout.items()):
            raise Stop("blocked", "restore the approved plans and tickets folders to resume")
        result.update({key: stored[key] for key in ("approved_scope", "approval_digest", "obligations",
                                                    "reviewed_revision", "delivery_id", "delivery_base")})
        if args.amend:
            parent = delivery.amendment(top, folder, result, stored)
        elif stored["approved_inputs"] != engineering.plan_key(folder):
            raise Stop("approval_required", "Approved inputs changed. Restore them or preview additions with "
                       "--resume " + feature + " --amend --dry-run", exits.ASK_USER)
    problems = proof.plan_issues(folder)
    if problems:
        result.update(terminal_reason="answer_only_proof", plan_issues=problems)
        raise Stop("blocked", proof.describe(problems[0]))
    if envvars.get("lanes") not in ("", "1"):
        raise Stop("blocked", "run builds tickets one at a time, it does not run lanes: unset the lanes setting or set it to 1")
    envvars.put("lanes", "1")
    if not resume or args.amend:
        doc = commands.optional(commands.resolve(folder))
        if doc.errors or not doc.value("Test").strip() or not settings.gate_every(doc.value("Gate"), "")[0]:
            raise Stop("blocked", "run requires approved, enabled checks with a Test fallback")
        if draft and commands.project(top).is_file() and (folder / "commands.md").exists():
            raise Stop("blocked", "remove duplicate draft commands and put Mode in spec.md")
        checked = checks.flow_status(None, feature, "--lint" if draft else "--check", root=folder.parent)
        if not checked.ok:
            raise Stop("blocked", "plan validation failed: " + checked.out[:350])
        preflight.coverage(top, folder, doc, task, result)
        revision = git.head(top)
        result["reviewed_revision"] = revision
        digest = routing.digest(folder, feature, revision=revision)
        if draft:
            receipt = folder.parent.parent / ("reviewed-" + feature + ".json")
            reviewed = json.loads(receipt.read_text(encoding="utf-8")) if receipt.is_file() else {}
            if not isinstance(reviewed, dict) or reviewed.get("digest") != digest or reviewed.get("route") != mode:
                raise Stop("planning_required", "the exact draft must pass independent review before approval")
            if not run_planning.checklist_complete(reviewed, mode, folder):
                raise Stop("planning_required", "the draft requires a complete numbered review")
            engineering.merge(result, reviewed.get(engineering.KEY, []))
            check_pending(result)
        result.update(plan=str(folder.relative_to(top)))
        fit, suggested, why = modefit.fit(folder)
        if fit == "raise":
            result["next_route"] = suggested
            raise Stop("escalation_required", why, exits.REPLAN)
        preflight.plan_obligations(top, folder, doc, mode, result)
        approval = delivery.preview(result, folder, doc, revision, digest, parent if args.amend else None)
        if args.dry_run:
            return finish(result, "preview", "review the plan and its configuration before approval")
        if not args.ci and not args.approve and sys.stderr.isatty():
            explain(result)
        decisions.approve(result["execution_mode"], args.approve, approval["approval_digest"], folder, mode)
        if digest != routing.digest(folder, feature) or not direct.clean(top):
            raise Stop("approval_required", "checkout changed during approval", exits.ASK_USER)
        config = commands.resolve(folder)
        if "preflight" not in result or config != commands.project(top):
            preflight.check(top, config, launcher, result, approved=doc)
        if digest != routing.digest(folder, feature):
            raise Stop("approval_required", "plan or commands changed during preflight", exits.ASK_USER)
        if draft:
            accepted = drive_result.plan_folder(top, feature, os.environ)
            reply = run_planning.conductor(top, feature, None)("plan-accept")
            if not reply.startswith("OK ") or routing.digest(accepted, feature) != digest:
                raise Stop("blocked", "accepted plan differs from the reviewed draft")
            if not git.commit_paths([accepted.relative_to(top)], "plan(%s): accept reviewed draft" % feature, top):
                raise Stop("blocked", "could not commit accepted plan")
            folder = accepted
            if (not direct.clean(top) or git.commit_sha("HEAD^", top) != revision or
                    git.changed_paths(revision, "HEAD", top, exclude=folder.relative_to(top).as_posix())):
                raise Stop("blocked", "checkout changed while committing the approved plan")
        if (not draft and git.head(top) != revision) or routing.digest(folder, feature, revision=revision) != digest:
            raise Stop("approval_required", "plan or commands changed after review", exits.ASK_USER)
    elif args.dry_run:
        return finish(result, "preview", "continue the saved session")
    else:
        config = commands.resolve(folder)
        preflight.check(top, config, launcher, result, approved=commands.read(config))
        if engineering.plan_key(folder) != stored["approved_inputs"]:
            raise Stop("blocked", "plan or commands changed during preflight")
    if not resume or args.amend:
        if (approval["approved_inputs"] != engineering.plan_key(folder)
                or approval["approved_acceptance"] != engineering.acceptance_key(folder)):
            raise Stop("approval_required", "the approved inputs changed during plan publication", exits.ASK_USER)
        delivery.approve(top, result, approval, layout)
    if resume and args.answer is not None:
        stop_policy.answer_pending(top, feature, args.answer)
    if resume and args.repair:
        stop_policy.repair_pending(top, feature)
    result["driver"] = "drive"
    path = drive_result.path(state.STATE_DIR, feature)
    previous = path.stat() if path.is_file() else None
    with open(os.devnull, "w") as sink, contextlib.redirect_stdout(sink), retro.wrapper(result):
        code = run_loop.main(feature, launcher, start=not resume, from_state=resume, exit_codes=True,
                            repair=args.repair)
    status = drive_result.status(code)
    if code == 2 or not path.is_file() or path.is_symlink() or path.stat() == previous:
        return finish(result, "blocked", "driver did not produce a result, check launcher and project setup", code or exits.STOP)
    result["driver_result"] = str(path)
    wake = json.loads(path.read_text(encoding="utf-8"))
    if (not isinstance(wake, dict) or wake.get("pending_delivery") is not True
            or wake.get("driver_exit_code") != code or not isinstance(wake.get("reason"), str)):
        raise ValueError("the driver handoff does not match this invocation")
    wake["reason"] = wake.get("driver_reason", wake["reason"])
    result["dispatch_digest"] = drive_spawn.dispatch_digest(binding.parent, feature)
    if wake["reason"] == "spawn" and not result["dispatch_digest"]:
        raise ValueError("the driver did not save the pending assignments")
    result["_driver_wake"] = wake
    for key in ("revision", "event_digest", "event_cutoff"):
        if key in wake:
            result[key] = wake[key]
    if code == exits.OTHER and wake.get("reason") == "spawn":
        status = "paused"
    result.update(retro.drive_summary(top, feature, wake))
    result.setdefault("model_usage", []).extend(model_metrics.safe(wake.get("model_usage")))
    engineering.merge(result, wake.get(engineering.KEY, []))
    check_pending(result)
    message = result.get("next_action", {}).get("action", "see driver_result for the decision and next action")
    if code == exits.ASK_USER:
        if wake.get("text", "").startswith(engineering.APPROVAL_PREFIX):
            status = "approval_required"
        message = wake.get("text", "Decision required")
    return finish(result, status, message, code)


def recheck(top, args, marker, result):
    saved = json.loads(marker.read_text(encoding="utf-8"))
    if not isinstance(saved, dict):
        raise Stop("blocked", "invalid direct checkpoint")
    result["execution_mode"].require_match(saved.get("execution_mode"))
    engineering.merge(result, saved.get(engineering.KEY, []))
    check_pending(result)
    if saved.get("ready") is not True:
        raise Stop("blocked", "interrupted builder, inspect and recover the original change manually")
    record = delivery.read(top, result["feature"])
    if not record or record.get("approvals") or saved.get("delivery_id") != record["delivery_id"]:
        raise Stop("blocked", "restore the original Quick delivery record")
    result["delivery_id"] = record["delivery_id"]
    base, scope = saved.get("base"), saved.get("scope")
    if (not isinstance(base, str) or len(base) not in (40, 64) or any(c not in "0123456789abcdef" for c in base)
            or not isinstance(scope, list) or not scope or not all(isinstance(x, str) for x in scope)):
        raise Stop("blocked", "invalid direct checkpoint")
    expected = direct_binding(top, result["feature"], result["execution_mode"], base, scope)
    if record.get("direct_binding") != expected or saved.get("plan_root") != expected["plan_root"]:
        raise delivery.CheckpointError("restore the original Quick baseline, scope and plan root")
    selected, _, why = plan_routing.choose("quick", {}, scope, top)
    if selected != "quick":
        raise Stop("escalation_required", why, exits.REPLAN)
    result.update(base=base, scope=scope, selected_route="quick", strategy="direct", source="session")
    if args.dry_run:
        return finish(result, "preview", "recheck direct change from its original baseline")
    config = commands.project(top)
    doc = commands.read(config)
    if git.show_text(base + ":.skywrights/commands.md", top) != doc.text:
        raise Stop("blocked", "project commands changed since the Quick baseline")
    preflight.check(top, config, None, result, approved=doc)
    verify_change(top, result)
    return finish(result, "completed", "verified from the saved baseline")


def reset_leftover(folder, feature):
    """The run state is what `reset` kept: its log ends in RESET, and the delivery records were retired."""
    rows = state.parse_log(state.read_text(state.file_path(folder, feature, "log")) or "")
    return bool(rows) and rows[-1][1] == "RESET" and not (delivery.read(folder.parent, feature) or {}).get("approvals")


def require_available(folder, feature):
    for path in folder.glob("flow-*.state"):
        other = path.name[len("flow-"):-len(".state")]
        session_file = drive_session.path(folder, other)
        handoff = session_file.is_file() and drive_session.read(folder, other).get("HANDOFF")
        if path.is_symlink() or handoff or state.load(path).get("owner"):
            raise Stop("blocked", "finish the active session in this worktree before starting a new feature")
    if state.state_path(folder, feature).exists() and not reset_leftover(folder, feature):
        raise Stop("blocked", "restore the saved session or inspect partial execution state")


def existing_draft(top, args, task, draft, result):
    feature, folder = result["feature"], draft.parent.parent
    request = folder / ("request-" + feature + ".md")
    brief = request.read_text(encoding="utf-8") if request.is_file() else ""
    if "What: " + json.dumps(task) not in brief.splitlines():
        raise Stop("blocked", "a different draft exists, inspect it before planning")
    receipt = folder / ("reviewed-" + feature + ".json")
    if (not receipt.exists() and not args.approve and not args.dry_run and args.launcher
            and all(p.is_dir() and not p.is_symlink() for p in draft.rglob("*"))):
        return new_task(top, args, task, draft, result)
    reviewed = json.loads(receipt.read_text(encoding="utf-8")) if receipt.is_file() else {}
    if not isinstance(reviewed, dict):
        raise ValueError("malformed review record")
    checkpoint = routing.Checkpoint(folder, feature, task, args.dry_run)
    facts = checkpoint.load()
    if not facts:
        raise Stop("blocked", "restore the original routing checkpoint for this draft")
    if args.assessment:
        updated = routing.assessment(args.assessment.read_text(encoding="utf-8"))
        plan_routing.choose("auto", updated, args.scope, top)
        facts = plan_routing.reconcile(facts, updated, top, args.scope)
    if args.scope and not facts.get("scope"):
        facts = dict(facts, scope=args.scope)
    required, scope, reason = plan_routing.choose("auto", facts, args.scope, top)
    if args.assessment or args.scope:
        checkpoint.save(facts, required, scope, top)
    result.update(scope=scope, routing_reason=reason)
    if facts.get("consult") or required == "explore":
        raise Stop("clarification_required", facts.get("question") or "resolve the assessment before approving", exits.ASK_USER)
    if reviewed.get("stopped") == routing.digest(draft, feature, revision="draft"):
        engineering.merge(result, reviewed.get(engineering.KEY, []))
        check_pending(result)
        raise Stop("blocked", engineering.INVALID + " Revise the draft before retrying.")
    mode = modefit.plan_mode(draft)
    if not mode:
        raise Stop("planning_required", "draft mode differs from selected route")
    if not plan_routing.covers(mode, required):
        result.update(selected_route=mode, next_route=required)
        raise Stop("escalation_required", f"revise the draft for the required {required} route and obtain a new review", exits.REPLAN)
    if (not args.approve and not args.dry_run and args.launcher and
            reviewed.get("digest") != routing.digest(draft, feature)):
        preflight.check(top, commands.project(top), args.launcher, result)
        agents = Agents(top, args.launcher, result, task)
        run_planning.review_draft(top, feature, draft, agents, mode)
    return planned(top, args, result, draft, draft=True, task=task)


def new_task(top, args, task, draft, result):
    feature = result["feature"]
    if args.launcher and not args.dry_run:
        preflight.check(top, commands.project(top), args.launcher, result)
    agents = Agents(top, args.launcher, result, task) if args.launcher and not args.dry_run else None
    checkpoint = routing.Checkpoint(draft.parent.parent, feature, task, args.dry_run)
    previous = checkpoint.load()

    def select(facts):
        selected, scope, reason = plan_routing.choose(args.route, facts, args.scope, top)
        if previous and selected != facts.get("route"):
            adjusted = plan_routing.reconcile(previous, dict(facts, route=selected, scope=scope), top)
            if adjusted["route"] != selected:
                return plan_routing.choose("auto", adjusted, args.scope, top)
        return selected, scope, reason

    def remember(facts):
        if facts.get("consult"):
            selected, scope, _ = select(facts)
            checkpoint.save(facts, selected, scope, top)

    if args.assessment:
        facts = routing.assessment(args.assessment.read_text(encoding="utf-8"))
        plan_routing.choose(args.route, facts, args.scope, top)
        if previous:
            facts = plan_routing.reconcile(previous, facts, top, args.scope)
        remember(facts)
        if facts.get("consult"):
            if not agents:
                raise Stop("clarification_required", facts["question"], exits.ASK_USER)
            if not direct.clean(top):
                raise Stop("blocked", "consultation requires a clean working tree")
            facts = agents.assess(facts, remember)
    elif previous.get("consult") or args.route == "auto" or (args.route == "quick" and not args.scope):
        if previous.get("consult") and not agents:
            raise Stop("clarification_required", previous["question"], exits.ASK_USER)
        if not agents:
            if not previous:
                raise Stop("planning_required", "supply --assessment, a launcher or an explicit route and scope")
            facts = previous
        else:
            if not direct.clean(top):
                raise Stop("blocked", "assessment requires a clean working tree")
            facts = agents.assess(previous or None, remember)
    else:
        facts = {}
        if previous:
            facts = plan_routing.reconcile(previous, dict(route=args.route, risk="low", scope=args.scope or
                                                      previous.get("scope", [])), top)
    selected, scope, reason = select(facts)
    if selected == "quick" and (preflight.requirements(task) or
                               commands.optional(commands.project(top)).value("Requirements")):
        selected, reason = "feature", "declared requirements need named acceptance checks"
    result.update(selected_route=selected, scope=scope, routing_reason=reason,
                  source="assessment" if facts else "override")
    result["strategy"] = {"quick": "direct", "explore": "discovery"}.get(selected, "planned")
    checkpoint.save(facts, selected, scope, top)
    if result["strategy"] == "direct":
        return quick(top, args, result, agents, scope)
    if selected != args.route and args.route != "auto":
        raise Stop("escalation_required", reason, exits.REPLAN)
    if args.dry_run:
        return finish(result, "preview", reason)
    if result["strategy"] == "discovery":
        if not agents:
            raise Stop("clarification_required", "choose an approach before planning", exits.ASK_USER)
        if not direct.clean(top):
            raise Stop("blocked", "discovery requires a clean working tree")
        agents.consult("po", "Identify options, tradeoffs and the decision needed before this request can proceed.")
        result["discovery"] = agents.answers[-1]["answer"][:1500]
        raise Stop("clarification_required", "choose an approach before planning", exits.ASK_USER)
    run_planning.prepare(top, feature, draft, agents, result)
    return planned(top, args, result, draft, draft=True, task=task)


def route(top, args, task, plan, result, saved=None):
    feature = result["feature"]
    folder = top / state.STATE_DIR
    session = drive_session.path(folder, feature)
    draft = folder / "draft" / feature
    marker = folder / ("direct-" + feature + ".json")
    if (folder.resolve() != folder or draft.resolve() != draft or marker.is_symlink() or
            state.file_path(folder, feature, "step").exists()):
        raise Stop("blocked", "inspect interrupted work or invalid state paths before continuing")
    if marker.exists():
        if args.amend or not args.resume or session.exists() or plan.exists() or args.approve or args.route not in ("auto", "quick"):
            raise Stop("blocked", "inspect prior direct work and use --resume to recheck the original scope")
        return recheck(top, args, marker, result)
    if any(folder.glob("direct-*.json")) or any(folder.glob("flow-*.step")):
        raise Stop("blocked", "another run has unverified work in this worktree")
    if args.resume or session.exists() or session.is_symlink():
        if not args.resume or (args.approve and not args.amend):
            raise Stop("blocked", "an existing session requires --resume without new task or approval")
        drive_session.read(folder, feature)
        if not state.state_path(folder, feature).is_file():
            raise Stop("blocked", "session is missing execution state")
        return planned(top, args, result, plan, resume=True)
    require_available(folder, feature)
    if saved and saved.get("approvals") and any(a.get("event_digest") for a in saved["attempts"]):
        raise delivery.CheckpointError("restore the original approved session before resuming")
    if saved and saved.get("direct_binding"):
        binding = saved["direct_binding"]
        last = next((a for a in reversed(saved["attempts"]) if a.get("strategy") == "direct"), {})
        if (not isinstance(binding, dict) or
                (not last.get("outcome", {}).get("scoped_success") and binding.get("base") != git.head(top))):
            raise delivery.CheckpointError("restore the missing Quick checkpoint before starting another edit")
    if args.plan or plan.exists():
        if task:
            raise Stop("blocked", "feature already has a plan, use --plan explicitly")
        return planned(top, args, result, plan)
    if draft.exists():
        return existing_draft(top, args, task, draft, result)
    if args.approve:
        raise Stop("blocked", "no plan to approve")
    return new_task(top, args, task, draft, result)


def explain(result):
    for row in result.get(engineering.KEY, []):
        if row["action"] != "proceed":
            print(row["action"], " - ".join(row[k] for k in ("summary", "reason", "evidence", "alternatives",
                  "impact", "recommendation") if k in row), file=sys.stderr)


def execute(top, args, task, plan, result, start):
    """Run and save the decision before releasing the worktree lock."""
    try:
        saved = delivery.read(top, result["feature"])
        code = route(top, args, task, plan, result, saved)
    except delivery.CheckpointError as err:
        result.update(feature_accepted=False, terminal_reason="stale_evidence", next_action=dict(
            owner="maintainer", action="Restore the complete checkpoint from the same job.",
            evidence=delivery.path(top, result["feature"]).relative_to(top).as_posix()))
        return finish(result, "blocked", str(err), exits.STOP)
    except Stop as err:
        code = finish(result, err.status, str(err), err.code)
    except KeyboardInterrupt:  # Ctrl-C or a termination request: the started agent's process tree has ended
        code = finish(result, "blocked", "the run was interrupted; its agent was stopped. Resume it to continue",
                      exits.STOP)
    except (OSError, ValueError, RuntimeError, run_loop.Wake, drive_session.Refused) as err:
        code = finish(result, "blocked", str(err)[:500], exits.STOP)
    if args.dry_run:
        return code
    wake = result.pop("_driver_wake", None)
    try:
        code = delivery.decide(top, result, code)
        delivery.record(top, result, envvars.get("session"))
    except (OSError, ValueError, RuntimeError) as err:
        for key in ("outcome", "delivery_id", "attempt"):
            result.pop(key, None)
        if result.get("strategy") == "planned":
            result["feature_accepted"] = False
        return finish(result, "blocked", "could not save delivery result: %s" % err, exits.STOP)
    if wake is not None:
        try:
            drive_result.publish(top, result, wake)
        except (OSError, ValueError, RuntimeError) as err:
            stop = exits.STOP
            result["feature_accepted"] = False
            result["outcome"].update(status="blocked", delivery_accepted=False, exit_code=stop,
                                     reason="publication_failed")
            result["status"] = "blocked"
            result["reason"] = "could not publish the driver result: %s" % err
            result["terminal_reason"] = "publication_failed"
            result.update(exit_code=stop, next_action=dict(owner="maintainer", evidence=result["driver_result"],
                          action="Restore the private result directory and retry the saved delivery."))
            delivery.record(top, result, envvars.get("session"), publication_failed=True)
            delivery_report.export(top, result)
            return stop
    if result["outcome"]["scoped_success"]:
        marker = top / state.STATE_DIR / ("direct-" + result["feature"] + ".json")
        try:
            marker.unlink()
        except OSError as err:
            print("skywrights: direct checkpoint cleanup failed: %s" % err, file=sys.stderr)
    if result.get("head") and result.get("strategy") == "direct":
        result["revision"] = result["head"]
    if "driver_result" not in result:
        retro.record(top, result["feature"], dict(
            result, revision=result["outcome"]["revision"],
            agent_calls=result["direct_agent_calls"] + result["driver_agent_calls"],
            duration_seconds=round(time.monotonic() - start, 3)))
    delivery_report.export(top, result)
    return code


def replan_prompt(args):
    top = Path.cwd().resolve()
    try:
        if not args.resume or args.dry_run or args.approve or args.answer is not None or args.repair or args.amend:
            raise ValueError("--replan-prompt takes --resume <feature> and nothing else")
        feature, _ = routing.identity(args, top, None)
        if git.toplevel() != top:
            raise ValueError("run from the root of a Git worktree")
        sys.stdout.write(run_planning.replan_prompt(top, feature, os.environ))
    except (OSError, ValueError, KeyError) as err:
        print("skywrights run: %s" % redaction.text(str(err)[:500], envvars.get("session")), file=sys.stderr)
        return 2
    return 0


def main(argv):
    args = options(argv)
    if args.replan_prompt:
        return replan_prompt(args)
    result = dict(execution_mode=decisions.Mode.CI if args.ci else decisions.Mode.INTERACTIVE, schema_version=1,
                  requested_route=args.route, consultations=[], direct_agent_calls=0, driver_agent_calls=0)
    result["operation"] = "resume" if args.resume else "run"
    top = Path.cwd().resolve()
    start = time.monotonic()
    changed = ("SKYWRIGHTS_MODE", "SKYWRIGHTS_UNATTENDED", envvars.CHANNEL)
    old = {key: os.environ.get(key) for key in changed}
    session = envvars.get("session")
    try:
        if git.toplevel() != top:
            raise ValueError("run from the root of a Git worktree")
        if args.route not in plan_routing.ROUTES:
            raise ValueError("unknown route")
        # Only the legacy subprocess boundary needs environment settings.
        os.environ["SKYWRIGHTS_UNATTENDED"] = "1" if args.ci else "0"
        envvars.put("driver", result["execution_mode"].driver)
        for key in (*envvars.SESSION_KEYS, "auto"):
            envvars.drop(key)
        os.environ.pop("SKYWRIGHTS_MODE", None)
        for flag in ("plan_revisions", "plan_checklist", "plan_docs_fix", "claude_structured"):
            if getattr(args, flag):
                envvars.put(flag, "1")
        if args.tickets_per_session is not None:
            envvars.put("tickets_per_session", args.tickets_per_session)
        if args.private_diagnostics is not None:
            envvars.put("private_diagnostics", args.private_diagnostics)
        if args.answer is not None and not args.resume:
            raise ValueError("--answer needs --resume: it answers the question a run stopped on")
        if args.repair and not args.resume:
            raise ValueError("--repair needs --resume: it answers the plan gap a run stopped on")
        if args.amend and not args.resume:
            raise ValueError("--amend requires --resume and a planned session")
        if (args.plan or args.resume) and (args.scope or args.assessment):
            raise ValueError("scope and assessment are inputs for a new task or ticket only")
        task = Path(args.ticket).read_text(encoding="utf-8") if args.ticket else args.task
        if not args.plan and not args.resume and (not task or not task.strip()):
            raise ValueError("provide a non-empty task or ticket")
        feature, plan = routing.identity(args, top, task)
        result["feature"] = feature
        if (top / state.STATE_DIR).resolve() != top / state.STATE_DIR:
            raise ValueError("state must be inside the repository")
        lock = contextlib.nullcontext() if args.dry_run else plan_lock.lock(top, "run/worktree", timeout=0)
        with lock, proc.terminate_as_interrupt(), contextlib.redirect_stdout(sys.stderr):
            if not args.dry_run:
                state.state_dir(top)
            code = execute(top, args, task, plan, result, start)
    except Stop as err:
        code = finish(result, err.status, str(err), err.code)
    except (OSError, ValueError, RuntimeError, run_loop.Wake, drive_session.Refused) as err:
        code = finish(result, "blocked", str(err)[:500], exits.STOP)
    finally:
        for key, value in old.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
    result = redaction.public(result, session)
    result["agent_calls"] = result["direct_agent_calls"] + result["driver_agent_calls"]
    result.update(exit_code=code, duration_seconds=round(time.monotonic()-start, 3))
    if not args.ci and sys.stderr.isatty():
        explain(result)
        print(f"{result['status']}: {result['reason']}", file=sys.stderr)
    print(json.dumps(result, sort_keys=True))
    return code
