"""Execute the approved Block Flow extension at a conductor verification boundary."""

import os
from pathlib import Path

from feature_flow.conductor import block_admission as admission
from feature_flow.conductor.errors import Stop
from feature_flow.infra import git, redaction, state
from feature_flow.conductor import gateskip
from feature_flow.infra.block_evidence import KEY, digest, encode, read_progress
from feature_flow.plan import tickets
from feature_flow.verify import checks, execution

_OUTPUT_LIMIT = 64 * 1024
_CONTINUE = "Run next to continue the conductor."
_COMPLETE = "Feature complete."


def active(c):
    try:
        return read_progress(c.all)
    except ValueError as err:
        raise Stop(str(err)) from err


def _trusted(c):
    if os.environ.get("FLOW_TRUSTED") != "1":
        raise Stop("run Block Flow through scripts/flow-trust.py")
    if Path.cwd().resolve() != c.top:
        raise Stop("run Block Flow from the top of the project worktree")


def _flow_present(c):
    path = c.plan / "flow.json"
    if path.exists() or path.is_symlink():
        return True
    path = path.absolute()
    if not path.is_relative_to(c.top):
        return False
    result = admission._git(c, "ls-tree", "HEAD", "--", path.relative_to(c.top).as_posix())
    return bool(result.stdout)


def _plan_tree(c, revision, path):
    out = admission._git(c, "rev-parse", "--verify", "%s:%s" % (revision, path))
    return out.stdout.strip() if not out.returncode else ""


def _head(c, checkout=None):
    result = git._git("--no-replace-objects", "rev-parse", "--verify", "HEAD^{commit}",
                      cwd=checkout or c.top, check=False)
    if result.returncode:
        raise Stop("cannot resolve Block Flow HEAD")
    return result.stdout.strip()


def _rows(config, revision):
    return [dict(item, added_in=revision, status="pending", attempts=[], evidence=None) for item in config]


def _definitions(data):
    fields = ("id", "check_id", "reason", "boundary", "ticket")
    return tuple({key: row[key] for key in fields if key in row} for row in _plain(data))


def _plain(data):
    """The checks the flow schedules: not the rows a route made when it ran a check."""
    return [row for row in data["checks"] if not row.get("routed")]


def _sequence(data):
    return (1 + len(data["revisions"]) + sum(len(item["attempts"]) for item in data["checks"])
            + len(data.get("routes", ())) + len(data.get("changes", ())))


def _save(c, data):
    c.all[KEY] = encode(data)
    c.save()


def clear_repair(c):
    c.all.update({"repair_sha": "", "repair_num": "", "repair_plan": "", "repair_flow_verified": ""})
    for key in ("repair_add_check", "repair_add_check_previous", "repair_add_check_draft",
                "repair_add_check_approved", "repair_add_check_commit"):
        c.all.pop(key, None)


def _pinned(c, data, *, repair=False):
    """Re-read the approved revision and ensure the current checkout still uses its contract."""
    _trusted(c)
    path = admission.plan_path(c)
    if path != data["path"]:
        raise Stop("Block Flow plan path changed since approval")
    head = _head(c)
    revision = data["plan_revision"]
    if admission._git(c, "merge-base", "--is-ancestor", revision, head).returncode:
        raise Stop("the approved Block Flow revision is no longer an ancestor of HEAD")
    current = admission.blobs(c, path, head, match_worktree=True)
    original = current if revision == head else admission.blobs(c, path, revision)
    if any(data[key] != value for key, value in admission.pins(original).items()):
        raise Stop("the approved Block Flow revision no longer matches its saved pin")
    for key, value in admission.pins(current).items():
        if value != data[key] and (key != "flow_digest" or not repair):
            raise Stop("Block Flow's flow.json, commands.md and spec.md are pinned; use plan repair for added checks")
    approved = admission.admit(c, original, revision)
    if approved.mode != data["mode"] or approved.checks != _definitions(data):
        raise Stop("the approved Block Flow and its saved check definitions disagree")
    return approved


def _restore_checkout(c):
    # A terminated test-first proof or batch can leave HEAD at a historical ticket commit.
    if (c.get("restore") or c.get("batch_restore")) and not c.scheduler().lanes:
        _trusted(c)
        c.scheduler().put_back()


def _unattended(c):
    return os.environ.get("FLOW_AUTO") == "1" or c.driver() == "agent"


def start(c):
    data = active(c)
    if data is not None:
        _restore_checkout(c)
        _pinned(c, data, repair=bool(c.all.get("repair_sha")))
        if data["version"] == 2 and not data["auto"] and _unattended(c):
            data["auto"] = True
            _save(c, data)
            c.log("BLOCK-AUTO")
        return
    if not _flow_present(c):
        return
    _trusted(c)
    if c.all.get("phase") or c.lane_sched().busy_lanes() or c.all.get("repair_sha") or c.all.get("owner"):
        raise Stop("approve and start Block Flow before dispatching any work for the feature")
    head = _head(c)
    path = admission.plan_path(c)
    files = admission.blobs(c, path, head, match_worktree=True)
    config = admission.admit(c, files, head)
    data = {
        "version": 2 if config.version == 3 else config.version, "path": path, "mode": config.mode, "initial_revision": head, "plan_revision": head,
        "checks": _rows(config.checks, head), "revisions": [], "next_action": _CONTINUE,
        **admission.pins(files),
    }
    if data["version"] == 2:
        data.update(auto=_unattended(c), routes=[], changes=[], pending=[])
    # The ordinary start saves the owner and the pin together.
    c.all[KEY] = encode(data)
    if data.get("auto"):
        c.log("BLOCK-AUTO")


def before_next(c):
    data = active(c)
    if data is None:
        if _flow_present(c):
            raise Stop("start the approved Block Flow through scripts/flow-trust.py before running next")
        return
    if data.get("next_action") == _COMPLETE:
        data["next_action"] = _CONTINUE
        _save(c, data)
    _restore_checkout(c)
    if c.all.get("block_stop"):  # a route to stop ended the run: every next prints it
        raise Stop(c.all["block_stop"])
    if not c.all.get("repair_sha"):
        _pinned(c, data)
        from feature_flow.conductor import block_decide

        block_decide.wait(c, data)
        return
    managed = c.all.get("repair_add_check")
    if managed and managed.startswith("propose:"):
        from feature_flow.conductor import block_propose

        return block_propose.settle(c, data)
    if managed and not c.all.get("repair_add_check_approved"):
        raise Stop("approve the reviewed Block Flow draft with feature-flow blocks add-check --approve before next")
    from feature_flow.conductor import block_repair

    head, files, added = block_repair._repair_candidate(c, data, draft=False)
    if not added:
        raise Stop("commit the reviewed flow.json addition, then run next")
    old = data["plan_revision"]
    candidate_digest = admission.pins(files)["flow_digest"]
    if managed and c.all["repair_add_check_approved"] != candidate_digest:
        raise Stop("the committed Block Flow draft does not match the explicit add-check approval")
    if managed:
        mode = admission._git(c, "diff", "--summary", c.all["repair_sha"], head,
                              "--", ":(literal)" + data["path"] + "/flow.json")
        if mode.returncode or mode.stdout:
            raise Stop("the committed Block Flow draft must preserve the original file mode")
    if c.all.get("repair_flow_verified") != candidate_digest:
        raise Stop("run repair-check on the exact flow.json you want to approve before next")
    data["plan_revision"] = head
    data["flow_digest"] = candidate_digest
    data["checks"].extend(_rows(added, head))
    data["revisions"].append({
        "sequence": _sequence(data), "old_revision": old, "new_revision": head,
        "reason": "\n".join(row["reason"] for row in added), "added": [row["id"] for row in added],
    })
    data["next_action"] = _CONTINUE
    clear_repair(c)
    _save(c, data)
    c.log("BLOCK-REPAIR %s %s" % (old[:12], head[:12]))


def verify_before_reset_or_resume(c):
    data = active(c)
    if data is not None:
        if c.all.get("repair_sha"):
            raise Stop("a Block Flow repair is pending; finish the approved repair with next")
        _pinned(c, data)


def _failure(row):
    return "Block Flow check %s failed. Review its evidence, fix the implementation, commit, and run next." % row["id"]


def _same_inputs(c, path, last, head):
    if last["head"] == head:
        return True
    if admission._git(c, "merge-base", "--is-ancestor", last["head"], head).returncode:
        return False
    # The addition of another verification step does not invalidate an existing success.
    return admission._git(c, "diff", "--quiet", last["head"], head, "--", ".",
                          ":(exclude,literal)" + path + "/flow.json").returncode == 0


def approved_flow_path(ws):
    """Return the single repaired plan file that the floor can exclude from this ticket's diff."""
    if KEY not in getattr(ws, "all", {}):
        return ""
    data = active(ws.c)
    if not data["revisions"]:
        return ""
    path = data["path"] + "/flow.json"
    result = git._git("--no-replace-objects", "diff", "--quiet", data["plan_revision"], "HEAD", "--",
                      ":(literal)" + path, cwd=ws.folder, check=False)
    if result.returncode:
        raise Stop("the Block Flow definition in this ticket's checkout differs from the approved revision")
    return path


def ticket_numbers(c):
    data = active(c)
    return {row["ticket"] for row in _plain(data) if "ticket" in row} if data else set()


def ticket(ws):
    """Run checks for the current ticket after its build checks and before review or deferral."""
    c = ws.c
    data = active(c)
    if data is None:
        return
    rows = [row for row in _plain(data) if row.get("ticket") == ws.get("num")]
    if not rows:
        return
    approved = _pinned(c, data)
    for row in rows:
        _run_check(c, data, row, approved.commands[row["check_id"]], Path(ws.folder or c.top).resolve())


def finish(c):
    """Run added feature checks before final review or DONE; verify late additions for resolved tickets."""
    data = active(c)
    if data is None:
        return
    rows = [row for row in data["checks"] if not row.get("routed") or row.get("required_at_end")]
    approved = _pinned(c, data) if rows else None
    for row in rows:
        if row["boundary"] == "ticket":
            resolved = any(tickets.number(path) == row["ticket"] and tickets.status(path) in tickets.DONE
                           for path in tickets.ticket_files(str(c.plan / "tasks")))
            if not resolved:
                raise Stop("Block Flow check %s requires resolved ticket %s" % (row["id"], row["ticket"]))
        _run_check(c, data, row, approved.commands[row["check_id"]], c.top)
    from feature_flow.conductor import block_routes

    block_routes.at(c, "after_tickets")


def routed_check(c, data, approved, step, num, folder, boundary):
    """Run the registered check a route reached, for ticket `num` (None for the feature), in its own row of the
    evidence: (row, None) when it passed, (row, its output) when it failed."""
    ident = step["id"] if num is None else "%s@%s" % (step["id"], num)
    row = next((item for item in data["checks"] if item["id"] == ident), None)
    if row is None:
        row = {"id": ident, "step": step["id"], "check_id": step["inputs"]["check_id"], "reason": step["reason"],
               "boundary": "feature" if num is None else "ticket", "routed": True,
               "added_in": data["initial_revision"], "status": "pending", "attempts": [], "evidence": None}
        if num is not None:
            row["ticket"] = num
        data["checks"].append(row)
    if boundary in ("after_build", "after_review"):
        row["required_at_end"] = True
    try:
        _run_check(c, data, row, approved.commands[row["check_id"]], folder)
    except Stop:
        if row["status"] != "failed":
            raise
        return row, row["evidence"]["output"]
    return row, None


def done(c):
    data = active(c)
    if data is not None:
        data["next_action"] = _COMPLETE
        c.all[KEY] = encode(data)


def _run_check(c, data, row, command, folder):
    head = _head(c, folder)
    checkout = folder.as_posix()
    if git.changes(cwd=folder):
        raise Stop("Block Flow checks require a clean worktree")
    attempts = row["attempts"]
    last = attempts[-1] if attempts else None
    command_digest = digest(command.encode("utf-8"))
    if last and last["command_digest"] != command_digest:
        raise Stop("saved evidence for Block Flow check %s does not match its approved binding" % row["id"])
    stamp = gateskip._stamp(folder, [command])
    if (last and stamp is not None and last.get("inputs") == stamp and last["checkout"] == checkout and last["status"] in ("passed", "failed")
            and not (last["status"] == "passed" and last["evidence"].get("output_truncated"))
            and _same_inputs(c, data["path"], last, head)):
        if last["status"] == "failed":
            raise Stop(_failure(row))
        return
    if last and last["status"] == "running":
        last["status"] = "interrupted"
    attempt = {
        "sequence": _sequence(data),
        "plan_revision": data["plan_revision"], "status": "running", "head": head, "checkout": checkout,
        "command_digest": command_digest, "inputs": stamp, "evidence": None,
    }
    attempts.append(attempt)
    row.update(status="running", evidence=None)
    data["next_action"] = (
        "Verification is running. If the trusted call was interrupted, check its status with "
        "doctor. Keep the original TRUST digest and session token."
    )
    _save(c, data)
    before = c.state_file.read_bytes()
    before_findings = state.read_bytes(c.findings_file)
    own_code = c.flow_code()[0]
    env = {key: value for key, value in os.environ.items() if key not in (
        "FLOW_SESSION", "FLOW_TRUST", "FLOW_TRUST_ACCEPT", "FLOW_TRUSTED", "FLOW_TAKEOVER",
        "FLOW_TRUST_STEP", "FLOW_TRUST_STEP_STATE",
    )}
    try:
        result = checks.smoke(command, c.gate_timeout or 30, cwd=folder, env=env, max_output=_OUTPUT_LIMIT)
        exit_code, timed_out, output, truncated = result.code, result.timed_out, result.out, result.output_truncated
    except OSError as err:
        exit_code, timed_out, output, truncated = 1, False, str(err), False
    if (c.state_file.parent.resolve() != c.state_file.parent or c.state_file.is_symlink()
            or c.findings_file.is_symlink() or state.read_bytes(c.state_file) != before
            or state.read_bytes(c.findings_file) != before_findings or c.flow_code()[0] != own_code):
        raise Stop("Block Flow check %s modified the conductor or its protected state" % row["id"])
    worktree_changed = bool(git.changes(cwd=folder)) or _head(c, folder) != head
    issue = ("verification output was truncated" if truncated else
             execution.problem(output, success=exit_code == 0))
    if stamp != gateskip._stamp(folder, [command]):
        issue = "verification inputs changed during execution"
    output = redaction.text(output)
    evidence = {
        "head": head, "checkout": checkout, "command_digest": command_digest, "exit_code": exit_code,
        "timed_out": timed_out, "output": output, "output_truncated": truncated,
        "worktree_changed": worktree_changed, "output_digest": digest(output.encode("utf-8")),
    }
    if issue:
        evidence["inconclusive"] = issue
    status = "passed" if exit_code == 0 and not timed_out and not worktree_changed and not issue else "failed"
    row.update(status=status, evidence=evidence)
    attempt.update(status=status, evidence=evidence)
    data["next_action"] = _CONTINUE if status == "passed" else _failure(row)
    _save(c, data)
    c.log("BLOCK-CHECK-%s %s" % (status.upper(), row["id"]))
    if status != "passed":
        raise Stop(_failure(row))
