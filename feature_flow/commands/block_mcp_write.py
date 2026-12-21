"""The MCP tools behind `blocks mcp --write`: diff and pending (read only) and the three that change a run.

No tool here approves or discards a change: a waiting change is answered by the user, in the terminal or the chat.
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

from feature_flow.commands import block_api
from feature_flow.commands.block_api import BlockCommandError
from feature_flow.plan import draft_edit

_TRUST = re.compile(r"TRUST ([0-9a-f]{16}\.[0-9a-f]{16})")
_CHANGE = re.compile(r"CHANGE (\w+) ([0-9a-f]{64})")
_REFUSED = re.compile(r"REFUSED (\w+) ([0-9a-f]{64})")
_SESSION = re.compile(r"owned by another session|FLOW_SESSION|FLOW_TRUST|TRUST digest|not a TRUST")
_PICK = re.compile(r"\S+")
_TEXT = {"type": "string"}


def _feature(feature):
    from feature_flow.infra.state import plain_feature

    if not plain_feature(feature) or not feature.isprintable():
        raise BlockCommandError("invalid_feature", "The feature must be a plain folder name.")


def _need_repo(top):
    if top is None:
        raise BlockCommandError("not_git_repo", "Run from a Git project or supply its directory at startup.")
    return Path(top)


def _write(path, text):
    temp = path.with_name(path.name + ".tmp")
    try:
        temp.write_text(text, encoding="utf-8", newline="\n")
        os.replace(temp, path)
    except OSError as exc:
        raise BlockCommandError("write_error", "Cannot write %s: %s" % (path.name, exc)) from exc


def save_draft(top, feature, flow):
    """Write a flow that validates into a draft folder that already exists: nowhere else."""
    _feature(feature)
    root = _need_repo(top).resolve()
    folder = root / ".feature-flow" / "state" / "draft" / feature
    if folder.is_symlink() or not folder.is_dir() or not folder.resolve().is_relative_to(root):
        raise BlockCommandError("no_draft", "There is no draft folder for %s to save into." % feature)
    result = block_api.validate(flow)
    if result.get("valid") is not True:
        issues = "; ".join("%s: %s" % (item["path"], item["message"]) for item in result.get("issues", []))
        raise BlockCommandError("invalid_flow", "The flow does not validate: %s" % issues)
    path = folder / "flow.json"
    text = json.dumps(flow, indent=2, ensure_ascii=True, allow_nan=False) + "\n"
    try:
        draft_edit.commit(folder, {path: text.encode("utf-8")})
    except draft_edit.NoDraft:
        raise BlockCommandError("no_draft", "There is no draft folder for %s to save into." % feature)
    except draft_edit.Frozen as exc:
        raise BlockCommandError("plan_accepted", "The plan for %s is accepted, so its draft cannot be saved into: %s"
                                % (feature, exc)) from exc
    except (OSError, ValueError) as exc:
        raise BlockCommandError("write_error", "Cannot write %s: %s" % (path.name, exc)) from exc
    return {"saved": True, "path": str(path)}


def _runner(top, feature, verb, args, session, trust):
    """(the lines, the next TRUST) of one trusted-runner call; the token is in the child's environment only."""
    from feature_flow.commands import blocks
    from feature_flow.commands.doctor import scripts_folder

    if not session or not trust:
        raise BlockCommandError("session_required", "Pass the run's session and its latest trust token.")
    runner = scripts_folder(top, require_package=True) / "flow-trust.py"
    if not runner.is_file():
        raise BlockCommandError("runner_unavailable", "Install Feature Flow's trusted runner before changing a run.")
    env = {key: value for key, value in os.environ.items()
           if key not in ("FLOW_SESSION", "FLOW_TRUST", "FLOW_TRUST_ACCEPT", "FLOW_TAKEOVER")}
    env.update(FLOW_SESSION=session, FLOW_TRUST=trust)
    command = [sys.executable, "-I", "-c", blocks._RUNNER_LOADER, str(runner.resolve()), blocks._RUNNER_PIN,
               feature, verb, *args]
    try:
        run = subprocess.run(command, cwd=str(top), env=env, stdin=subprocess.DEVNULL, capture_output=True,
                             encoding="utf-8", errors="replace")
    except (OSError, ValueError) as exc:
        raise BlockCommandError("runner_unavailable", "Cannot run the Feature Flow trusted runner: %s" % exc) from exc
    lines = run.stdout.splitlines()
    found = _TRUST.fullmatch(lines[0]) if lines else None
    return (lines[1:] if found else lines), (found[1] if found else None), run.returncode, run.stderr


def _stopped(lines, code, stderr):
    stop = next((line for line in lines if line.startswith("STOP")), None)
    if stop is not None:
        raise BlockCommandError("session_refused" if _SESSION.search(stop) else "stopped", stop)
    if code:
        raise BlockCommandError("stopped", "The trusted runner exited %d: %s" % (code, (stderr or "").strip()[-400:]))


def propose(top, feature, proposal, session, trust):
    """Send a proposal to the run. It never approves or discards: a change that waits is the user's to answer."""
    _feature(feature)
    root = _need_repo(top).resolve()
    state = root / ".feature-flow" / "state"
    state.mkdir(parents=True, exist_ok=True)
    path = state / ("propose-%s.json" % feature)
    _write(path, json.dumps(proposal, indent=2, ensure_ascii=True, allow_nan=False) + "\n")
    lines, token, code, stderr = _runner(root, feature, "propose", [str(path)], session, trust)
    _stopped(lines, code, stderr)
    refused = next((_REFUSED.match(line) for line in lines if _REFUSED.match(line)), None)
    change = refused or next((_CHANGE.fullmatch(line) for line in lines if _CHANGE.fullmatch(line)), None)
    if change is None:
        raise BlockCommandError("stopped", "The run printed no change: %s" % " | ".join(lines)[-400:])
    if refused:
        outcome = "refused"
    else:
        outcome = "adopted" if any(line.startswith("ADOPTED ") for line in lines) else "pending"
    return {"class": change[1], "digest": change[2], "outcome": outcome, "lines": lines, "trust": token}


def decide(top, feature, step, role, pick, reason, session, trust, lane=None):
    """Record the pick of a `decide` step for the role that may answer it; an `ask_human` is the user's."""
    _feature(feature)
    root = _need_repo(top).resolve()
    waiting = [item for item in block_api.pending(root, feature)["decisions"] if item["step"] == step]
    if not waiting:
        raise BlockCommandError("no_decision", "No Block Flow decision %s is pending." % step)
    if any(item["kind"] == "ask_human" for item in waiting):
        raise BlockCommandError("user_decision", "Step %s asks the user: only the user answers it." % step)
    if any(item["by"] != role for item in waiting):
        raise BlockCommandError("wrong_role", "Step %s is answered by %s, not %s." % (step, waiting[0]["by"], role))
    if not _PICK.fullmatch(pick):
        raise BlockCommandError("invalid_pick", "The pick must be one option id with no spaces.")
    state = root / ".feature-flow" / "state"
    state.mkdir(parents=True, exist_ok=True)
    path = state / ("flow-decide-%s.txt" % feature)
    _write(path, "DECIDE: %s %s\n" % (pick, " ".join(reason.split())))
    extra = [] if lane is None else [str(lane)]
    lines, token, code, stderr = _runner(root, feature, "decide", [step, str(path), *extra], session, trust)
    _stopped(lines, code, stderr)
    return {"step": step, "pick": pick, "lines": lines, "trust": token}


def tools(top):
    """{action: (description, properties, required, handler, read_only)} of the five tools behind `--write`."""
    feature = {"type": "string", "description": "The project's feature name."}
    token = {"session": {"type": "string", "description": "The run's session token."},
             "trust": {"type": "string", "description": "The latest TRUST token of the run."}}
    return {
        "diff": ("Classify an inline flow against its mode's template: its mode, class and each change.",
                 {"flow": {"description": "The inline JSON value to inspect."}}, ["flow"], block_api.diff, True),
        "pending": ("List the decisions and the proposed change waiting for an answer, and who answers each.",
                    {"feature": feature}, ["feature"], lambda feature: block_api.pending(top, feature), True),
        "save_draft": ("Save a valid flow into the feature's existing draft folder.",
                       {"feature": feature, "flow": {"description": "The inline JSON flow to save."}},
                       ["feature", "flow"], lambda feature, flow: save_draft(top, feature, flow), False),
        "propose": ("Propose a change to the running flow. A change that needs the user's yes stays waiting.",
                    {"feature": feature, "proposal": {"type": "object", "description": "{reason, flow, tickets?} or v3 {reason, edit: {id, inputs}}"},
                     **token}, ["feature", "proposal", "session", "trust"],
                    lambda **arguments: propose(top, **arguments), False),
        "decide": ("Record the pick of a pending decide step for the role that answers it.",
                   {"feature": feature, "step": _TEXT, "role": _TEXT, "pick": _TEXT, "reason": _TEXT, **token,
                    "lane": {"type": ["string", "integer"]}},
                   ["feature", "step", "role", "pick", "reason", "session", "trust"],
                   lambda **arguments: decide(top, **arguments), False),
    }
