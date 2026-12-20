"""`feature-flow doctor <feature> --portable`: can this machine carry on the run? Read-only.

For a CI runner that is thrown away after each job: the next job restores .feature-flow/state/, checks out the
pushed branch and installs the same feature-flow version, then runs this before `drive --from-state`. Each check is
one row, `ok` or `FIX` with the one thing to do; the command exits 1 when any check needs a fix.
"""

import subprocess
from pathlib import Path

from feature_flow.commands import drive_session, drive_spawn
from feature_flow.infra import state

KEYS = ("base", "plan_sha", "repair_sha")  # run state keys that name commits the run measures from


def _git(top, *args):
    done = subprocess.run(["git", "--no-optional-locks"] + list(args), cwd=str(top), stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, universal_newlines=True)
    return done.returncode, done.stdout.strip()


def checks(feature, top, trust_check, scripts):
    """[(label, ok, text)]: each check of the restored machine."""
    top = Path(top)
    folder = top / state.STATE_DIR
    rows = []
    needed = ["flow-%s.state" % feature, "flow-%s.trust" % feature, "flow-%s.log" % feature]  # .findings: once any
    missing = [name for name in needed if not (folder / name).is_file()]
    rows.append(("state files", not missing, "all there: %s" % ", ".join(needed) if not missing else
                 "missing %s: restore the whole .feature-flow/state/ folder from the last job" % ", ".join(missing)))
    code, shallow = _git(top, "rev-parse", "--is-shallow-repository")
    rows.append(("history", shallow != "true", "full" if shallow != "true" else
                 "shallow clone: check out with full history (actions/checkout fetch-depth: 0, or git fetch "
                 "--unshallow)"))
    run = state.load(folder / needed[0]) if (folder / needed[0]).is_file() else {}
    lost = []
    for key, value in sorted(run.items()):
        if (key in KEYS or key.endswith(".base")) and value:
            if _git(top, "cat-file", "-e", "%s^{commit}" % value)[0] != 0:
                lost.append("%s=%s" % (key, value[:12]))
    rows.append(("commits", not lost, "the run's base and plan commits are reachable" if not lost else
                 "not in this checkout: %s. check out the branch the last job pushed, with full history"
                 % ", ".join(lost)))
    step = folder / ("flow-%s.step" % feature)
    rows.append(("last step", not step.exists(), "finished cleanly" if not step.exists() else
                 "a conductor call was cut off (%s is left, and its receipt was on the old machine): a person must "
                 "check the state, findings and Git changes; set FLOW_DRIVE_MINUTES below the job's time limit so it "
                 "does not happen again" % step.name))
    try:
        session = drive_session.read(folder, feature)
    except drive_session.Refused as err:
        rows.append(("session", False, "%s. without it: start again with FLOW_TAKEOVER=1" % err))
        return rows
    rows.append(("session", True, "%s holds the digest and token" % drive_session.path(folder, feature).name))
    kind, text = trust_check(top, scripts, feature, session["FLOW_TRUST"])
    fix = {"stale": "the saved digest is older than the run state: restore the state folder and the session file "
                    "from the same job",
           "changed": "the flow's code differs from the last job's: install the same feature-flow version the same "
                      "way (same skills and plugin)"}
    rows.append(("digest", kind == "ok", "matches the flow's files and the run state" if kind == "ok" else
                 "%s: %s. %s" % (kind, text, fix.get(kind, "run `feature-flow doctor %s` and look" % feature))))
    if kind == "ok":
        from feature_flow.commands import delivery
        from feature_flow.commands.drive import wake_for

        try:
            if delivery.checkpoint(top, feature):
                delivery.restore_handoff(top, feature)
                rows.append(("delivery", True, "approval, scope and session match"))
        except (OSError, RuntimeError, ValueError) as err:
            rows.append(("delivery", False, str(err)))

        try:
            pending = drive_spawn.pending(folder, top, feature, session["FLOW_TRUST"],
                                          lambda line: wake_for(line, feature))
            if pending is not None:
                rows.append(("dispatch", True, "the saved prompts match the pending assignments"))
        except drive_spawn.Handback as err:
            rows.append(("dispatch", False, err.text))
    return rows


def render(feature, rows):
    width = max(len(label) for label, _, _ in rows)
    lines = ["doctor --portable for %s (read-only: nothing was changed)" % feature]
    lines += ["  %s  %s  %s" % (label.ljust(width), "ok " if ok else "FIX", text) for label, ok, text in rows]
    return "\n".join(lines) + "\n"
