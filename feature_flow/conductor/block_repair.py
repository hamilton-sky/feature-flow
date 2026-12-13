"""Plan repair for the approved Block Flow: the prompt, the candidate and its check."""

from feature_flow.conductor import block_admission as admission, block_runtime, contract
from feature_flow.conductor.errors import Stop
from feature_flow.infra import git
from feature_flow.plan import tickets


def repair_prompt(c, data, consulted, *, check_id=None, draft_digest=None):
    block_runtime._trusted(c)
    if c.all.get("repair_add_check") and c.all["repair_add_check"] != check_id:
        raise Stop("use feature-flow blocks add-check to manage the pending Block Flow draft")
    if not c.all.get("repair_sha"):
        block_runtime._pinned(c, data)
        if git.changes(cwd=c.top):
            raise Stop("commit the current work before opening a Block Flow repair")
        head = block_runtime._head(c)
        tree = block_runtime._plan_tree(c, head, data["path"])
        if not tree:
            raise Stop("cannot identify the Block Flow repair baseline")
        c.all.update({"repair_sha": head, "repair_num": "", "repair_plan": tree, "repair_flow_verified": ""})
        if check_id is not None:
            c.all["repair_add_check"] = check_id
            c.all["repair_add_check_previous"] = data["next_action"]
            c.all["repair_add_check_draft"] = draft_digest
            data["next_action"] = "Use feature-flow blocks add-check to review, approve or discard the draft."
        else:
            data["next_action"] = "Review the added checks with repair-check and commit the approved flow.json."
        block_runtime._save(c, data)
        c.log("REPAIR-PROMPT")
    text = (
        "Add in-scope named verification to %s/flow.json. Append a version 1 run_check step with a new ID "
        "and a concrete reason tied to the approved feature. For feature verification put the ID in "
        "build-approved.inputs.then and use needs [\"tickets\"] and inputs {check_id}. For a specific ticket "
        "put the ID in tickets.inputs.steps and use needs [\"build\"] and inputs {check_id, ticket}. "
        "Use an existing Block check binding from commands.md. Keep every existing step and all other files as "
        "approved. Edit only flow.json. The session that started you runs repair-check, commits the checked file on "
        "the user's approval or under prior user delegation that explicitly covers this check and scope, and "
        "runs next.\n\n---\n\n%s\n" % (data["path"], contract.block("planner"))
    )
    if consulted:
        from feature_flow.conductor.planning import Planner

        text += "\nConsultants' answers\n\n" + Planner(c).read_text(consulted, "consultants' answers")
    return text


def _repair_candidate(c, data, *, draft):
    block_runtime._trusted(c)
    path = admission.plan_path(c)
    sha, tree = c.all.get("repair_sha"), c.all.get("repair_plan")
    if not sha or not tree:
        raise Stop("no Block Flow repair is pending; run replan-prompt repair first")
    if block_runtime._plan_tree(c, sha, path) != tree:
        raise Stop("cannot identify the Block Flow repair baseline")
    head = block_runtime._head(c)
    if admission._git(c, "merge-base", "--is-ancestor", sha, head).returncode:
        raise Stop("the Block Flow repair baseline is no longer an ancestor of HEAD")
    baseline = admission.blobs(c, path, sha)
    if any(value != data[key] for key, value in admission.pins(baseline).items()):
        raise Stop("the Block Flow repair baseline no longer matches the approved plan")
    # Compare the full repair delta, including all tracked and untracked worktree changes.
    changed = admission._git(c, "diff", "--name-only", "--no-renames", "-z", sha, head)
    flow_path = path + "/flow.json"
    committed = set(changed.stdout.rstrip("\0").split("\0")) - {""}
    dirty = set(git.changes(cwd=c.top))
    if changed.returncode or committed - {flow_path} or dirty - ({flow_path} if draft else set()):
        raise Stop("a Block Flow repair may change only %s" % flow_path)
    if not draft and head == sha:
        return head, baseline, ()
    files = admission.blobs(c, path, head, match_worktree=True, repair_draft=draft)
    proposal = admission.admit(c, files, head).checks
    existing = block_runtime._definitions(data)
    if proposal[:len(existing)] != existing or len(proposal) <= len(existing):
        raise Stop("Block Flow repair must retain every existing check and append at least one new named check")
    added = proposal[len(existing):]
    if c.get("batch"):
        members = {tickets.number(item) for item in c.get("batch").split() + [c.ticket()]}
        if any(row.get("ticket") in members for row in added):
            raise Stop("finish the active batch before repairing a verification check for one of its tickets")
    return head, files, added


def repair_check(c, data, *, check_id=None):
    if c.all.get("repair_add_check") and c.all["repair_add_check"] != check_id:
        raise Stop("use feature-flow blocks add-check to review the pending Block Flow draft")
    _, files, added = _repair_candidate(c, data, draft=True)
    c.all["repair_flow_verified"] = admission.pins(files)["flow_digest"]
    c.save()
    return "\n".join(["OK repair check of %s" % c.feature] + [
        "Add %s (%s): %s" % (row["id"], row["check_id"], row["reason"]) for row in added
    ])
