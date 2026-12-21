"""The machine-readable end of a drive run, for scripts and CI: `.feature-flow/state/result-<feature>.json`, written
on every WAKE beside the handoff file, and one exit code per WAKE reason.

The file contains private handoff text. Export the sanitized retrospective for CI. The exit codes are on only
with FLOW_UNATTENDED=1 or `drive --exit-codes`, since an orchestrating session reads exit 0 and the WAKE line today.
"""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import feature_flow
from feature_flow.infra import redaction
from feature_flow.infra.runner import ALL_SESSION_VARIABLES as SESSION_VARIABLES
from feature_flow.plan import tickets as plan_tickets
from feature_flow.conductor.policy import engineering
from feature_flow.infra import state

SCHEMA = 1
EXIT_CODES = {"done": 0, "ask-user": 10, "replan": 11, "stop": 12, "limit": 13, "time": 14, "handoff": 15,
              "launcher": 16, "waiting": 18}
OTHER = 17  # lanes, spawn, unknown: whatever else hands the run back
# The `run` status each driver reason reports; any other exit is "blocked". Exit codes live only in EXIT_CODES.
STATUS = {"done": "completed", "ask-user": "clarification_required", "replan": "escalation_required",
          "limit": "paused", "time": "paused", "handoff": "paused", "waiting": "waiting"}


def unattended(environ):
    return environ.get("FLOW_UNATTENDED", "") == "1"


def exit_code(reason):
    return EXIT_CODES.get(reason, OTHER)


def status(code):
    return next((name for reason, name in STATUS.items() if EXIT_CODES[reason] == code), "blocked")


def path(state_dir, feature):
    return Path(state_dir) / ("result-%s.json" % feature)


def plan_folder(top, feature, environ):
    return Path(top) / (environ.get("FLOW_DIR") or "plans") / feature


def ticket_list(top, feature, environ):
    """[{num, title, status, story?, level?}] of the feature's tickets, in number order; [] when none can be read."""
    folder = plan_tickets.ticket_folder(plan_folder(top, feature, environ), environ)
    try:
        graph = plan_tickets.Graph(plan_tickets.ticket_files(folder))
    except (OSError, ValueError):
        return []
    found = []
    for num in graph.order:
        item = {"num": "%02d" % num if isinstance(num, int) else str(num), "title": graph.title.get(num, ""), "status": graph.stat.get(num, "unknown")}
        if graph.story.get(num):
            item["story"] = graph.story[num]
        if graph.level.get(num):
            item["level"] = graph.level[num]
        found.append(item)
    return found


def run_eval(top, feature, environ):
    """Evaluate an unattended run without introducing files into the feature's checkout."""
    out = top.resolve() / state.STATE_DIR / "eval" / feature
    found = out / "eval.json"
    if (not state.plain_feature(feature) or out.resolve() != out
            or found.is_symlink() or (out / "eval-verdict.md").is_symlink()):
        return None, "eval output path is redirected"
    env = {k: v for k, v in environ.items() if k not in SESSION_VARIABLES}
    code = "import sys; sys.path.insert(0, %r); from feature_flow.command import main; sys.exit(main(sys.argv[1:]))"
    argv = [sys.executable, "-I", "-c", code % str(Path(feature_flow.__file__).resolve().parents[1]),
            "eval", feature, "--out", str(out)]
    try:
        done = subprocess.run(argv, cwd=str(top), env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True, encoding="utf-8", errors="replace", timeout=600)
    except (OSError, subprocess.TimeoutExpired) as err:
        return None, "eval did not run: %s" % err
    if done.returncode != 0 or not found.is_file():
        return None, "eval failed (exit %s): %s" % (done.returncode, " ".join((done.stderr or done.stdout).split())[:400])
    return found, None


def record(top, feature, environ, wake, code, when, evaluate=False):
    """The result as a dict. With evaluate, a done run is evaluated first so `eval` names its eval.json."""
    from feature_flow.commands import retro, retro_events

    top = Path(top)
    cutoff = retro_events.evidence(top / state.STATE_DIR, feature)
    found, error = None, None
    if wake.reason == "done" and not retro.wrapped():
        if evaluate:
            found, error = run_eval(top, feature, environ)
        else:
            candidate = plan_folder(top, feature, environ) / "eval.json"
            found = candidate if candidate.is_file() else None
    result = {**cutoff, "schema": SCHEMA, "feature": feature, "version": feature_flow.__version__, "reason": wake.reason,
              "text": wake.text, "line": wake.line, "exit_code": code, "tickets": ticket_list(top, feature, environ),
              "eval": found.relative_to(top).as_posix() if found is not None and _inside(found, top) else
              (str(found) if found is not None else None),
              "limit_reset": getattr(wake, "reset", None),
              "handoff": ".feature-flow/state/handoff-%s.md" % feature, "finished_at": when}
    from feature_flow.conductor import health  # pyrepnix's report on the run, when it kept one

    result["health"] = health.line(health.read(top / ".feature-flow" / "state", feature)) or None
    if error:
        result["eval_error"] = error
    from feature_flow.commands import drive_unattended  # the unattended policies' record, when there is one

    result["assumptions"], result["repairs"] = drive_unattended.listed(top / ".feature-flow" / "state", feature)
    engineering.merge(result, engineering.saved(state.load(state.state_path(top / state.STATE_DIR, feature))))
    return redaction.public(result, environ.get("FLOW_SESSION"))


def _inside(found, top):
    try:
        found.resolve().relative_to(top.resolve())
        return True
    except ValueError:
        return False


def write(state_dir, feature, result):
    """Write the result atomically; the folder is the run's state folder."""
    target = path(state_dir, feature)
    standard = target.parent.parts[-2:] == (".feature-flow", "state")
    if standard:
        from feature_flow.commands import retro, retro_events
        if "event_digest" not in result:
            result = {**result, **retro_events.evidence(target.parent, feature)}
    if standard and retro.wrapped():
        # This is an internal handoff until run has durably committed the decision.
        result = dict(result, pending_delivery=True, driver_exit_code=result["exit_code"],
                      exit_code=result["exit_code"] or EXIT_CODES["stop"], feature_accepted=False)
        if result["reason"] == "done":
            result.update(reason="pending", driver_reason="done")
        write_json(target, result)
        return
    write_json(target, result)
    if standard:
        retro.record(target.parents[2], feature, result, drive=True)


def publish(top, result, wake):
    """Publish the compatibility view only after the canonical attempt exists."""
    from feature_flow.commands import retro

    feature = result["feature"]
    wake.pop("pending_delivery", None)
    for key in ("exit_code", "outcome", "feature_accepted", "delivery_id", "attempt", "approval_digest",
                "delivery_base", "approved_scope", "obligations", "evidence", "status"):
        if key in result:
            wake[key] = result[key]
    if not result["feature_accepted"] and wake["reason"] == "done":
        wake.update(reason="stop", text=result["reason"])
    target = path(top / state.STATE_DIR, feature)
    write_json(target, wake)
    if result["feature_accepted"] and result["execution_mode"] == "ci":
        try:
            found, error = run_eval(top, feature, os.environ)
            if error:
                wake["eval_error"] = redaction.diagnostic(error)
                result.setdefault("warnings", []).append("Evaluation unavailable")
                print("feature-flow: evaluation unavailable", file=sys.stderr)
            if found:
                result["eval"] = wake["eval"] = found.relative_to(top).as_posix()
            write_json(target, wake)
        except Exception:
            result.setdefault("warnings", []).append("Evaluation unavailable")
            print("feature-flow: evaluation unavailable", file=sys.stderr)
    # Capture the final driver view once, including any evaluation result.
    with retro.wrapper(result):
        retro.record(top, feature, wake, drive=True)


def write_json(target, result):
    write_text(target, json.dumps(result, indent=2, sort_keys=True) + "\n")


def write_text(target, text):
    state_dir = target.parent
    state_dir.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(dir=str(state_dir), prefix=".result-", suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as out:
            out.write(text)
        os.replace(name, str(target))
    except BaseException:
        if os.path.exists(name):
            os.unlink(name)
        raise
