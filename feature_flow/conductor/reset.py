"""`reset`: put the feature back to a clean start. The tickets stay the truth; only the conductor's note and
counters go."""

import os
import re
import shutil
import time
from pathlib import Path

from feature_flow.plan import tickets
from feature_flow.infra import consultations, git, state, suggest
from feature_flow.infra.block_evidence import KEY
from feature_flow.conductor import block_runtime, repair, resume as run_resume
from feature_flow.conductor.errors import Stop
from feature_flow.conductor.phases import specialty
from feature_flow.conductor.policy import engineering
from feature_flow.conductor.store import RunState
from feature_flow.conductor.workspace import Workspace


def reset(c, num=None):
    """Reopen a half-built ticket (or ticket num), commit that, and forget the run."""
    if not c.plan.is_dir():
        hint = suggest.hint(c.feature, suggest.features(c.root)).strip()
        raise Stop("no plan folder %s%s" % (c.plan, ". " + hint if hint else ""))
    if c.all.get("review_conflict") or c.all.get("review_correction") or c.all.get("review_repairs"):
        raise Stop("address the pending negative review before resetting")
    owner = c.get("owner")
    if owner and os.environ.get("FLOW_TAKEOVER", "0") != "1":
        raise Stop("%s is owned by session %s. if that session is closed or dead, run reset with FLOW_TAKEOVER=1"
                   % (c.feature, owner[:8]))
    block_runtime.verify_before_reset_or_resume(c)
    repair.check_recovery(c)
    paths = tickets.ticket_files(str(tickets.ticket_folder(c.plan)))
    bases = run_resume.ticket_bases(c)  # where the tickets in progress started, before the state goes
    if num is not None:
        chosen = [p for p in paths if tickets.number(p) == num.zfill(2)]
        if not chosen:
            raise Stop("no ticket %s in %s" % (num, c.plan))
    else:
        chosen = [p for p in paths if tickets.status(p) in tickets.RESET]
    problems = c.lane_sched().lane_problems()  # before anything changes: a refusal leaves no partial reset
    if problems:
        raise Stop("reset would drop the lanes of %s and lose work: %s. then run reset again"
                   % (c.feature, "; ".join(problems)))
    reopened = [path for path in chosen if tickets.status(path) != "open"]
    if reopened:
        if any(not state.local_path(p) or not Path(p).is_file() for p in reopened):
            raise Stop("reset requires regular ticket files inside the checkout")
        indexed = git._git("--literal-pathspecs", "ls-files", "-v", "-z", "--error-unmatch",
                           "--", *reopened, check=False)
        if (indexed.returncode
                or git._git("--literal-pathspecs", "status", "--porcelain", "--", *reopened).stdout):
            raise Stop("selected tickets have uncommitted changes. Save or commit them before reset")
        if any(entry and (entry[0] == "S" or entry[0].islower()) for entry in indexed.stdout.split("\0")):
            raise Stop("reset cannot inspect selected tickets marked assume-unchanged or skip-worktree. "
                       "Clear those Git index flags before reset")
        nums = ", ".join(tickets.number(p) for p in reopened)
        # A path-only commit does not stage files first. Preserve pre-existing index entries on failure.
        original = {Path(path): Path(path).read_bytes() for path in reopened}
        try:
            for path in reopened:
                tickets.set_open(path)
            message = "chore(%s): reset %s to open" % (c.feature, nums)
            if git._git("--literal-pathspecs", "commit", "--only", "-q", "-m", message, "--", *reopened, check=False).returncode:
                raise Stop("could not commit reset of %s. Check Git hooks and permissions before retrying" % nums)
        except Exception:
            for path, data in original.items():
                path.write_bytes(data)
            raise
    dropped = c.lane_sched().drop_lanes()
    had_run = c.state_file.is_file()
    keys = (KEY, run_resume.STARTS, run_resume.FORGOT, repair.SUSPENDED, repair.CONFLICT, "deferred", "reviewed", "fast",
            "accept_round", "accept_num", "accept_rulings", "accept_ruled",
            "delivery_id", "delivery_digest", "test_evidence", "review_conflict",
            "approved_inputs", "approved_acceptance", "approved_gate_every", engineering.KEY, "engineering_error")
    reopened_nums = {tickets.number(p) for p in reopened}
    keys += tuple(k for k in c.all if k == "completion_base" or
                  (k.startswith("ticket_pass.") and k.split(".", 1)[1] not in reopened_nums))
    if c.all.get("budget"):
        keys += ("budget", "spent", "budget_offer")
    kept = {k: c.all[k] for k in keys if c.all.get(k)}  # a deferred ticket still owes its review,
    # and a budget's time stays spent
    specialty.after_reset(c, kept)
    if "consultations" in c.all:
        kept["consultations"] = consultations.after_reset(c.all)
    if c.all.get("phase") == "test" and c.all.get("test_base"):  # the tester's tests are judged after the reset
        kept.update({k: c.all[k] for k in ("phase", "num", "test_base", "test_mode", "test_note") if c.all.get(k)})
    if kept and c.all.get("specialty_sha"):
        kept["specialty_sha"] = c.all["specialty_sha"]
    if getattr(c.all, "damage", None) and c.state_file.is_file():  # the damaged bytes stay, for a person to recover
        shutil.copyfile(str(c.state_file), str(c.state_file.with_name(
            "%s.damaged-%s" % (c.state_file.name, time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())))))
    for path, kind in ((c.state_file, "state"), (c.findings_file, "findings")):
        state.remove(path, kind)
    # Recovery patches may be the only copy of a user's work. Keep them across resets.
    folder = c.state_file.parent
    scoped = state.handoffs(folder, c.feature, create=False)
    for path in scoped.glob("*"):
        if path.is_file() or path.is_symlink():
            path.unlink()
    # Never infer lane or plan ownership from a shared filename.
    name = re.escape(c.feature)
    owned = re.compile(
        rf"ask-{name}\.(?:question|answer|why)|scout-{name}-(?:plan\.key|\d+\.txt)|"
        rf"prompt-{name}-(?:\d+\.md|[a-f0-9]{{24}}\.reply)"
    )
    for path in folder.glob("*"):
        if owned.fullmatch(path.name) and (path.is_file() or path.is_symlink()):
            path.unlink()
    if not reopened and not had_run and not dropped:
        return "OK nothing to reset for %s. run %s %s" % (c.feature, c.invoke, c.feature)
    if any(event == "ROLE-ASSIGNED" for _, event, _ in state.parse_log(state.read_text(c.log_file) or "")):
        kept["role_generation"] = str(c.num_all("role_generation") + 1)
    c.all = RunState(c.state_file, kept)
    lost = []  # tickets whose own commits stop counting: their next build starts at HEAD
    for num_, base in sorted(bases.items()):
        if num is not None and num_ != num.zfill(2):
            continue
        if git.commit_sha(base) and git.is_ancestor(base, "HEAD"):
            own = run_resume.own_commits(base, c.plan)
            if own:
                run_resume.remember(c, num_, base, run_resume.FORGOT)
                kept[run_resume.FORGOT] = c.all[run_resume.FORGOT]
                lost.append("%s had %d commit(s) since it started at %s, which no longer count: its next build "
                            "starts from HEAD. to keep them, run `feature-flow resume %s %s` instead of next"
                            % (num_, len(own), base[:10], c.feature, num_))
    Workspace.__init__(c, c)
    if kept.get("phase") == "test":
        c.snapshot_code()  # the code as it is now, an upgrade included, is what the judging holds the tester to
    if kept:
        c.save()
    c.log("RESET")
    done = ["cleared the run state"] if had_run else []
    if kept.get("deferred"):
        done.append("kept %d ticket(s) built in fast mode for the feature review" % len(c.deferred()))
    if kept.get("phase") == "test":
        done.append("kept the tester's commits since %s for the conductor to judge" % kept["test_base"][:12])
    if kept.get(repair.SUSPENDED):
        done.append("kept the partial work on ticket(s) %s for after their prerequisites" % ", ".join(repair.suspended(c)))
    done += dropped
    done += ["reopened %s" % tickets.name(p) for p in reopened]
    done += lost
    return "OK %s. run %s %s" % (", ".join(done), c.invoke, c.feature)


def counters(c):
    """The run's phase limit and counters, when a reset left none: the tester it kept is judged first."""
    if "limit" not in c.all:
        c.all["limit"] = c.run_limit()
        c.all.setdefault("runs", 0)
        c.all.setdefault("done", 0)
