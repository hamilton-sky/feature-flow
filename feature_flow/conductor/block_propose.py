"""Propose a change to the running Block Flow. The ratchet sorts it: adopted by the script, waiting for the user's
yes, or refused. It shares add-check's repair bookkeeping (`repair_sha`, the draft in the worktree, block_commit)."""

import json
import re
import shutil
import tempfile
from pathlib import Path

from feature_flow.conductor import block_admission as admission, block_commit, block_repair, block_runtime
from feature_flow.conductor.errors import Stop
from feature_flow.infra import git
from feature_flow.infra.block_evidence import digest, reject_constant, unique_object
from feature_flow.plan import block_catalog, block_ratchet, lint, tickets as plan_tickets
from feature_flow.plan.block_program import compile_program

MARK = "propose:"  # `repair_add_check` of a repair this module manages: MARK + the change's digest
LIMIT = 256 * 1024
_FIELDS = {"reason", "flow", "tickets"}
_TICKET = re.compile(r"[0-9]{2}-[A-Za-z0-9][A-Za-z0-9_-]*\.md")


class Refused(Exception):
    """The lines `propose` prints, with exit 1, for a change it refused. The refusal is recorded."""


def change_digest(files, reason):
    """The SHA-256 of the exact bytes a change would commit (each path and its content) and its reason."""
    parts = [("%s\0%d\0" % (path, len(files[path]))).encode("utf-8") + files[path] + b"\0" for path in sorted(files)]
    return digest(b"".join(parts) + reason.encode("utf-8"))


def waiting(c):
    """The digest of the change that waits for the user's yes, or None."""
    mark = c.all.get("repair_add_check") or ""
    return mark[len(MARK):] if mark.startswith(MARK) else None


def _edited(original, edit):
    """Expand a single step edit against the pinned document, before normal validation and review."""
    if not isinstance(edit, dict) or set(edit) != {"id", "inputs"} or not isinstance(edit["id"], str):
        raise Stop("edit must name one step id and its inputs")
    inputs = edit["inputs"]
    if not isinstance(inputs, dict) or not inputs:
        raise Stop("edit.inputs must be a nonempty object")
    flow = json.loads(original)
    if flow["version"] != 3:
        raise Stop("a single step edit requires a version 3 Block Flow")
    program = compile_program(flow)
    step = next((s for s in program.ticket_steps + program.run_steps if s["id"] == edit["id"]), None)
    if step is None:
        raise Stop("edit must name a ticket or run step of the approved flow")
    step.setdefault("inputs", {}).update(inputs)
    return flow


def _read(name, original):
    """The (reason, flow, tickets) of a proposal file: at most 256 KiB, read as strictly as flow.json is."""
    path = Path(name)
    if not path.is_file():
        raise Stop("the proposal %s is not a file" % name)
    try:
        with path.open("rb") as handle:
            raw = handle.read(LIMIT + 1)
    except OSError as err:
        raise Stop("cannot read the proposal %s: %s" % (name, err.strerror or err)) from err
    if len(raw) > LIMIT:
        raise Stop("the proposal %s is larger than %d bytes" % (name, LIMIT))
    try:
        doc = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object, parse_constant=reject_constant)
    except (ValueError, RecursionError) as err:
        raise Stop("the proposal %s is not valid JSON: %s" % (name, err)) from err
    if isinstance(doc, dict) and set(doc) == {"reason", "edit"}:
        doc = {"reason": doc["reason"], "flow": _edited(original, doc["edit"])}
    if not isinstance(doc, dict) or not {"reason", "flow"} <= set(doc) <= _FIELDS:
        raise Stop("a proposal requires reason and either edit or flow (with optional tickets)")
    reason, flow, tickets = doc["reason"], doc["flow"], doc.get("tickets")
    if not isinstance(reason, str) or not reason.strip() or len(reason) > 4096 or not reason.isprintable():
        raise Stop("provide a single-line reason of 1 to 4096 characters for the change")
    if not isinstance(flow, dict):
        raise Stop("the proposal's flow must be a whole flow document, a JSON object")
    tickets = {} if tickets is None else tickets
    if not isinstance(tickets, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in tickets.items()):
        raise Stop("the proposal's tickets must map new ticket file names to their text")
    return reason.strip(), flow, tickets


def _open(c):
    block_runtime._trusted(c)
    data = block_runtime.active(c)
    if data is None:
        raise Stop("start the approved Block Flow before proposing a change")
    if data["version"] != 2:
        raise Stop("blocks propose needs a version 2 or 3 Block Flow")
    c.check_owner()
    if not c.get("owner"):
        raise Stop("start a session before proposing a Block Flow change")
    if c.lane_sched().busy_lanes() or c.all.get("phase", "") not in ("", "build", "ask"):
        raise Stop("finish the busy lanes or pending phase before proposing a Block Flow change")
    if c.get("restore") or c.get("batch_restore"):
        raise Stop("restore the conductor checkout before proposing a Block Flow change")
    return data


def _adopts(old, cls):
    return cls == "stricter" and old.get("adopt") == "stricter"


def _ticket_problem(c, data, head, tickets):
    """The first reason the proposed tickets cannot be added to the plan, or None."""
    folder = data["path"] + "/tasks"
    try:
        taken = admission._ticket_numbers(c, head)
    except Stop as err:
        return str(err)
    listed = admission._git(c, "ls-tree", "--name-only", "-z", head, "--", folder + "/")
    existing = {Path(item).name for item in listed.stdout.split("\0") if item}
    for name in sorted(tickets):
        number, text = plan_tickets.number(name), tickets[name]
        if not _TICKET.fullmatch(name):
            return "%s is not a NN-slug.md ticket file name" % name
        if name in existing:
            return "%s is an existing ticket: a proposal may add tickets, not change them" % name
        if number in taken:
            return "ticket number %s is taken" % number
        if re.search(r"(?m)^[ \t]*Floor:", text):
            return "%s has a Floor: line" % name
    start = max((int(item) for item in taken if item.isdigit()), default=0) + 1
    if sorted(int(plan_tickets.number(name)) for name in tickets) != list(range(start, start + len(tickets))):
        return "new tickets must take the next free numbers, from %02d" % start
    with tempfile.TemporaryDirectory(dir=c.state_file.parent, prefix="propose-") as temp:
        plan = Path(temp) / "plan"
        shutil.copytree(c.top / data["path"], plan)
        for name in tickets:
            (plan / "tasks" / name).write_bytes(tickets[name].encode("utf-8"))
            if plan_tickets.status(plan / "tasks" / name) != "open":
                return "%s must have Status: open" % name
        errors, _ = lint.plan_problems(str(plan), cwd=str(c.top), strict=False)
    return errors[0] if errors else None


def _drafted(c):
    """The paths of the new ticket files the waiting change adds."""
    return json.loads(c.all.get("repair_tickets") or "[]")


def _committed(c, head, paths):
    """The bytes of each of paths at head."""
    objects = {}
    for item in paths:
        found = admission._git(c, "rev-parse", "%s:%s" % (head, item))
        if found.returncode:
            raise Stop("the committed Block Flow change lacks the new ticket %s" % item)
        objects[item] = found.stdout.strip()
    return admission._git_blobs(objects, cwd=c.top)


def _drafts_match(c, ident, reason, flow_path, flows, paths):
    """Whether the ticket files in the worktree, with one of the flow files `flows`, are what `ident` proposed."""
    found = {item: admission._worktree_file(c.top / item) for item in paths}
    return None not in found.values() and any(
        change_digest({flow_path: flow, **found}, reason) == ident for flow in flows)


def _sort(c, approved, old, new, files, head, tickets=(), problem=None):
    """(class, why) of the proposed flow. A flow that cannot be validated and admitted is forbidden."""
    if problem:
        return "forbidden", problem
    if new.get("version") != old.get("version") or new.get("version") not in (2, 3):
        return "forbidden", "a Block Flow proposal must stay a version %s flow" % (old.get("version") if old.get("version") in (2, 3) else 2)
    try:
        findings = block_catalog.validate_flow(new)
        if not findings["valid"]:
            issue = findings["issues"][0]
            return "forbidden", "invalid Block Flow at %s: %s" % (issue["path"], issue["message"])
        admission.admit(c, files, head)
    except block_catalog.BlockValidationUnavailable as err:
        return "forbidden", "cannot admit Block Flow: %s" % err
    except Stop as err:
        return "forbidden", " ".join(str(err).split())
    found = block_ratchet.classify(old, new, checks=set(approved.commands), tickets=set(tickets))
    return found["class"], "; ".join(item["why"] for item in found["changes"] if item["class"] == found["class"])


def _record(c, data, ident, cls, outcome, by, reason):
    row = {"sequence": block_runtime._sequence(data), "digest": ident, "class": cls, "outcome": outcome, "by": by,
           "summary": reason, "old_revision": data["plan_revision"], "new_revision": None}
    data["changes"].append(row)
    return row


def _log(c, ident, cls, outcome):
    c.log("BLOCK-CHANGE-%s %s %s" % (cls.upper(), ident[:12], outcome))


def _new(c, data, name):
    path = data["path"] + "/flow.json"
    head = block_runtime._head(c)
    if admission._git(c, "diff", "--cached", "--quiet").returncode:
        raise Stop("finish staged changes before proposing a Block Flow change")
    if git.changes(cwd=c.top):
        raise Stop("commit or stash the current work before proposing a Block Flow change")
    approved = block_runtime._pinned(c, data)
    files = admission.blobs(c, data["path"], head, match_worktree=True)
    original = files["flow.json"]
    reason, new, tickets = _read(name, original)
    raw = (json.dumps(new, indent=2, ensure_ascii=True) + "\n").encode("utf-8")
    if new == json.loads(original):
        raw = original  # the flow stays as the user approved it, byte for byte
    extra = {data["path"] + "/tasks/" + item: tickets[item].encode("utf-8") for item in tickets}
    ident = change_digest({path: raw, **extra}, reason)
    problem = _ticket_problem(c, data, head, tickets) if tickets else None
    cls, why = _sort(c, approved, json.loads(original), new, {**files, "flow.json": raw}, head, tickets, problem)
    if cls == "none":
        raise Stop("the proposal does not change the Block Flow")
    shown = block_commit.draft_diff(path, original, raw) + "".join(
        block_commit.draft_diff(item, b"", extra[item]) for item in sorted(extra))
    shown = "%sCHANGE %s %s\n" % (shown, cls, ident)
    unattended = data["auto"] or block_runtime._unattended(c)
    adopt = _adopts(json.loads(original), cls)
    if cls == "forbidden" or (unattended and not adopt and cls in ("stricter", "looser")):
        if cls == "stricter":
            why = "the approved flow does not say adopt: stricter, and an unattended run has nobody to say yes"
        elif cls == "looser":
            why = "a looser change needs the user's yes, and an unattended run has nobody to say it: " + why
        _record(c, data, ident, cls, "refused", "script", reason)
        block_runtime._save(c, data)
        _log(c, ident, cls, "refused")
        raise Refused("%sREFUSED %s %s: %s" % (shown, cls, ident, why))
    flow_digest = digest(raw)
    block_repair.repair_prompt(c, data, None, check_id=MARK + ident, draft_digest=flow_digest)
    _record(c, data, ident, cls, "pending", "script", reason)
    data["next_action"] = "A Block Flow change waits for the user's yes: feature-flow blocks propose."
    c.all["repair_flow_verified"] = flow_digest
    c.all["repair_tickets"] = json.dumps(sorted(extra))
    block_runtime._save(c, data)
    _log(c, ident, cls, "pending")
    try:
        if raw != original:
            block_commit.write_draft(c.top / path, raw)
        for item in sorted(extra):
            with (c.top / item).open("xb") as stream:
                stream.write(extra[item])
    except OSError as err:
        raise Stop("cannot write the Block Flow draft: %s" % err) from err
    if not adopt:
        return "%sAPPROVAL %s" % (shown, ident)
    block_commit.write_commit(c, _message(c, ident), head, path, raw, flow_digest)
    settle(c, data)
    return "%sADOPTED %s %s" % (shown, cls, ident)


def _message(c, ident):
    return "plan(%s): adopt Block Flow change %s" % (c.feature, ident[:12])


def _candidate(c, data, *, draft):
    """(head, the repair's baseline files, the files now, their admission): the repair may change flow.json only."""
    block_runtime._trusted(c)
    path = admission.plan_path(c)
    sha, tree = c.all.get("repair_sha"), c.all.get("repair_plan")
    if not sha or not tree or block_runtime._plan_tree(c, sha, path) != tree:
        raise Stop("cannot identify the Block Flow repair baseline")
    head = block_runtime._head(c)
    if admission._git(c, "merge-base", "--is-ancestor", sha, head).returncode:
        raise Stop("the Block Flow repair baseline is no longer an ancestor of HEAD")
    baseline = admission.blobs(c, path, sha)
    if any(value != data[key] for key, value in admission.pins(baseline).items()):
        raise Stop("the Block Flow repair baseline no longer matches the approved plan")
    flow_path = path + "/flow.json"
    changed = admission._git(c, "diff", "--name-only", "--no-renames", "-z", sha, head)
    committed = set(changed.stdout.rstrip("\0").split("\0")) - {""}
    dirty = set(git.changes(cwd=c.top))
    allowed = {flow_path, *_drafted(c)}
    if changed.returncode or committed - allowed or dirty - (allowed if draft else set()):
        raise Stop("a Block Flow change may change only %s" % ", ".join(sorted(allowed)))
    files = admission.blobs(c, path, head, match_worktree=True, repair_draft=draft)
    return head, baseline, files, admission.admit(c, files, head)


def settle(c, data):
    """The change is committed: record its revision and close the repair. Before the yes, stop and say what waits."""
    ident = waiting(c)
    row = next((item for item in data["changes"] if item["digest"] == ident and item["outcome"] == "pending"), None)
    if row is None:
        raise Stop("the waiting Block Flow change %s has no record; discard it" % (ident or "")[:12])
    if not c.all.get("repair_add_check_approved"):
        raise Stop("a Block Flow change %s (%s) waits for the user's yes: feature-flow blocks propose %s --approve %s "
                   "or --discard %s" % (ident[:12], row["class"], c.feature, ident, ident))
    head, baseline, files, admitted = _candidate(c, data, draft=False)
    if head == c.all["repair_sha"]:
        raise Stop("commit the approved Block Flow change, then run next")
    candidate = admission.pins(files)["flow_digest"]
    if c.all["repair_add_check_approved"] != candidate or c.all.get("repair_flow_verified") != candidate:
        raise Stop("the committed Block Flow change does not match the approval")
    drafted = _drafted(c)
    if drafted and change_digest({data["path"] + "/flow.json": files["flow.json"], **_committed(c, head, drafted)},
                                 row["summary"]) != ident:
        raise Stop("the committed new tickets do not match the approved Block Flow change")
    mode = admission._git(c, "diff", "--summary", c.all["repair_sha"], head,
                          "--", ":(literal)" + data["path"] + "/flow.json")
    if mode.returncode or mode.stdout:
        raise Stop("the committed Block Flow change must preserve the original file mode")
    existing = block_runtime._definitions(data)
    if admitted.checks[:len(existing)] != existing:
        raise Stop("a Block Flow change cannot drop or reorder a check the run already schedules")
    added = admitted.checks[len(existing):]
    by = "script" if _adopts(json.loads(baseline["flow.json"]), row["class"]) else "user"
    outcome = "adopted" if by == "script" else "approved"
    old = data["plan_revision"]
    data["plan_revision"] = head
    data["flow_digest"] = candidate
    data["checks"].extend(block_runtime._rows(added, head))
    data["revisions"].append({
        "sequence": block_runtime._sequence(data), "old_revision": old, "new_revision": head,
        "reason": row["summary"], "added": [item["id"] for item in added], "change": ident,
    })
    row.update(outcome=outcome, by=by, new_revision=head)
    c.all.pop("repair_tickets", None)
    data["next_action"] = block_runtime._CONTINUE
    block_runtime.clear_repair(c)
    block_runtime._save(c, data)
    _log(c, ident, row["class"], outcome)


def _answer(c, data, ident, discard, pending):
    if pending is None:
        raise Stop("no Block Flow change is waiting for an answer")
    if ident != pending:
        raise Stop("use the waiting Block Flow change's exact digest %s" % pending)
    head, path, baseline = block_runtime._head(c), data["path"] + "/flow.json", c.all["repair_sha"]
    candidate = c.all.get("repair_flow_verified")
    row = next((item for item in data["changes"] if item["digest"] == ident and item["outcome"] == "pending"), None)
    if row is None:
        raise Stop("the waiting Block Flow change %s has no record" % ident[:12])
    drafted = _drafted(c)
    if discard:
        pinned = admission.blobs(c, data["path"], head)["flow.json"]
        if drafted and not _drafts_match(c, ident, row["summary"], path, (admission._worktree_file(c.top / path), pinned),
                                         drafted):
            raise Stop("the Block Flow draft changed since review; leave it for manual review")
        row.update(outcome="discarded", by="user")
        line = block_commit.discard(c, data, "change %s" % ident, candidate, head, path, baseline)
        for item in drafted:
            (c.top / item).unlink()
        c.all.pop("repair_tickets", None)
        c.save()
        _log(c, ident, row["class"], "discarded")
        return line
    if admission._git(c, "diff", "--cached", "--quiet").returncode and not block_commit.recover_index(
            c, head, baseline, path, candidate, drafted):
        raise Stop("finish staged changes before approving a Block Flow change")
    _, _, files, _ = _candidate(c, data, draft=True)
    if admission.pins(files)["flow_digest"] != candidate or (
            drafted and not _drafts_match(c, ident, row["summary"], path, (files["flow.json"],), drafted)):
        raise Stop("the Block Flow draft changed since review; show the diff again before approving or discarding")
    summary = admission._git(c, "diff", "--summary", baseline, "--", ":(literal)" + path)
    if summary.returncode or summary.stdout:
        raise Stop("the Block Flow change must preserve the file's mode")
    if head == baseline:
        block_commit.write_commit(c, _message(c, ident), head, path, files["flow.json"], candidate,
                                  {item: admission._worktree_file(c.top / item) for item in drafted})
    elif c.all.get("repair_add_check_approved") != candidate:
        # The user committed the reviewed draft themselves (a commit hook): this approval covers it.
        c.all["repair_add_check_approved"] = candidate
        c.save()
    settle(c, data)
    return "COMMITTED Block Flow change %s" % ident


def propose(c, name="", *, approval=None, discard=False):
    """Sort a proposed change to the flow, or answer the one that waits: approval=<digest>, discard=<digest>."""
    data = _open(c)
    pending = waiting(c)
    if c.all.get("repair_sha") and pending is None:
        raise Stop("another Block Flow repair is pending")
    if approval is not None:
        return _answer(c, data, approval, discard, pending)
    if pending:
        raise Stop("a Block Flow change %s is already waiting" % pending[:12])
    return _new(c, data, name)
