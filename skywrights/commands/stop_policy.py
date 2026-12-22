"""Who answers a stop: one policy for `skywrights run`, keyed by the kind of stop and the same in both execution modes.

    stop kind              interactive (a person is there)              ci (SKYWRIGHTS_UNATTENDED=1, nobody is)
    question (ask-user)    the person                                   SKYWRIGHTS_ON_ASK_USER=stop|po
    repair (a plan gap)    the person                                   SKYWRIGHTS_ON_REPAIR=stop|allow, max 3
    re-plan                the person                                   stop (exit 11)
    plan approval          the person, then the digest                  --approve <digest> only
    engineering approval   the person                                   stop (exit 10)
    pause (limit, time,    tell the person; they resume                 stop (exit 13, 14, 15); resume in the next job
    handoff)
    spawn                  the skill spawns the named roles             stop (exit 17); the controller dispatches

"The person" asks on the terminal when stdin and stderr are a tty (decisions.ask). Without a tty the run ends with the same
result JSON and exit code a CI run gives, so a skill can relay the question and call `run --resume <feature>` again, with
`--answer TEXT` for a question, `--repair` for a plan gap or `--approve <digest> --amend` for added tickets. An interactive run never answers for the
person: SKYWRIGHTS_ON_ASK_USER and SKYWRIGHTS_ON_REPAIR are read in ci only. Every ci default is `stop`, so a run does no
more on its own than it was allowed.

    SKYWRIGHTS_ON_ASK_USER=po         the product owner's answer is final: flow-po is asked for the final call, it is written
                                under `## Consulted (user)` marked as an unattended assumption, committed, logged
                                `ASSUMPTION <ticket> <answer>`, and the run carries on. A PO that still says USER stops it.
    SKYWRIGHTS_ON_REPAIR=allow        a ticket stopped by a plan gap (it stayed unresolved after its attempts, or the
                                conductor says to fix the plan) gets a plan repair with no person: the feature-planner
                                repairs the plan, `repair-check` must say OK (one more round on BLOCKED), and the
                                repair must not relax a check. It is committed as `plan(<feature>): repair the plan`,
                                logged `REPAIR-UNATTENDED <ticket> <why>`, and the gate, floor guard and reviews run on
                                the rebuild as always. At most 3 (REPAIR_MAX) per run and one per ticket.

What was done is kept in .skywrights/state/unattended-<feature>.json and listed in the result file (`assumptions`, `repairs`).
"""

import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

from skywrights.infra import envvars, redaction
from skywrights.infra import state as run_state
from skywrights.commands import decisions
from skywrights.conductor.policy import engineering

POLICIES = {"SKYWRIGHTS_ON_ASK_USER": ("stop", "po"), "SKYWRIGHTS_ON_REPAIR": ("stop", "allow")}
REPAIR_MAX = 3
ASKED = re.compile(r"^(\S+) asks you: (.*)\. answer it at the end of (\S+) under `## Consulted \(user\)`", re.S)
WAITING = re.compile(r"Waiting for a committed answer under `## Consulted \(user\)` in (\S+)")
GAP = re.compile(r"is still unresolved after \d+ attempt|fix the plan \(replan-prompt repair\)")
# kind: (who answers interactively, who answers in ci). A setting name is read in ci only; "digest" is `--approve`.
TABLE = {
    "question": ("person", "SKYWRIGHTS_ON_ASK_USER"),
    "repair": ("person", "SKYWRIGHTS_ON_REPAIR"),
    "replan": ("person", "stop"),
    "plan_approval": ("person", "digest"),
    "engineering_approval": ("person", "stop"),
    "pause": ("person", "stop"),
    "spawn": ("skill", "stop"),
    "stop": ("person", "stop"),
}
CHECK_KEYS = ("Build", "Test", "Lint", "Smoke", "Quick", "Typecheck", "Security", "Acceptance", "Gate", "Sensitive",
              "Floorguard", "Rules", "Lanes", "Mode")


def kind(wake):
    """The stop kind of a wake (a key of TABLE). A plain STOP, a launcher failure and the rest are `stop`: nobody answers them."""
    text = wake.text or ""
    if text.startswith(engineering.APPROVAL):
        return "engineering_approval"
    if text.startswith((engineering.BLOCKED, engineering.INVALID)):
        return "stop"
    if wake.reason in ("stop", "replan") and GAP.search(text):
        return "repair"
    if wake.reason == "ask-user":
        return "question"
    if wake.reason == "replan":
        return "replan"
    if wake.reason in ("limit", "time", "handoff"):
        return "pause"
    return wake.reason if wake.reason == "spawn" else "stop"


def answerer(mode, stop, policy):
    """Who answers this kind of stop in this mode: "person", "skill", "po", "allow", "digest" or "stop" (nobody)."""
    interactive, ci = TABLE[stop]
    if mode != decisions.Mode.CI:
        return interactive
    return policy[ci] if ci in POLICIES else ci


def write_answer(top, feature, rel, ticket, text, by):
    """Append an answer under `## Consulted (user)` of the ticket and commit that file alone; False when it cannot."""
    top = Path(top)
    path = (top / rel).resolve()
    text = redaction.text(" ".join(text.split()))
    if not text or not path.is_file() or not path.is_relative_to(top.resolve()):
        return False
    with open(str(path), "a", encoding="utf-8") as out:
        out.write("\n## Consulted (user)\n\n%s%s\n" % (by, text))
    for argv in (["add", "--", rel], ["commit", "-q", "-m", "chore(%s): %s answer" % (feature, ticket), "--", rel]):
        if subprocess.run(["git"] + argv, cwd=str(top), capture_output=True).returncode:
            return False
    return True


def settings(environ):
    """{name: value} of the policies, each checked; ValueError names a bad one. Off without SKYWRIGHTS_UNATTENDED=1."""
    found = {}
    for name, allowed in POLICIES.items():
        value = (environ.get(name) or "stop").strip()
        if value not in allowed:
            raise ValueError("%s must be %s, not %r" % (name, " or ".join(allowed), value))
        found[name] = value
    limit = (envvars.get("repair_max", environ=environ) or str(REPAIR_MAX)).strip()
    if not limit.isdigit():
        raise ValueError("the repair_max setting must be a whole number, not %r" % limit)
    found["repair_max"] = int(limit)
    return found


def execution_policy(mode, launcher, router, environ):
    """The execution settings that must match preview, approval and resume."""
    return {
        "execution_mode": mode,
        "launcher": launcher,
        "models": router.fingerprint(),
        **{key: "1" for key in ("claude_structured", "plan_revisions", "plan_checklist", "plan_docs_fix")
           if envvars.get(key, environ=environ) == "1"},
        "limits": {**{key: envvars.get(key, environ=environ) for key in (
            "gate_timeout", "tickets_per_session", "budget", "agent_timeout", "scouts", "max_review_rounds",
            "max_retries", "reviewers", "review", "base_gate", "gate_full", "fast", "batch", "health",
            "relay", "depth_lock", "small_files", "small_lines")},
            "drive_minutes": environ.get("SKYWRIGHTS_DRIVE_MINUTES", "")},
        "smoke_digest": hashlib.sha256(envvars.get("smoke", "", environ=environ).encode()).hexdigest(),
        "gate_inputs": envvars.get("gate_inputs", environ=environ) or None,
        "unattended": settings(environ) if mode == "ci" else {},
    }


def check_binding(top, feature, launcher, router, environ):
    from skywrights.commands import delivery, retro
    layout = delivery.checkpoint(Path(top), feature, starting=not envvars.get("session", environ=environ))
    if layout is None:
        return
    delivery.restore_handoff(top, feature)
    approved = layout.get("execution_policy")
    mode = "ci" if environ.get("SKYWRIGHTS_UNATTENDED", "") == "1" else "interactive"
    if approved is not None and approved != execution_policy(mode, launcher, router, environ):
        raise ValueError("restore the approved execution policy before driving this session")
    if not retro.wrapped():
        raise ValueError("continue this approved delivery with skywrights run --resume " + feature)


def relaxes(diff, feature):
    """The first change of a plan diff that relaxes a check, or None. Removing or changing a commands.md check line,
    a story's depth or a Floor line, adding a Floor line, a `Check: none` or removing a line of a ticket's ```check
    block or `## Done when` all relax; Touches, new tickets, new checks and prose do not."""
    current, block, section = "", False, ""
    for line in diff.splitlines():
        if line.startswith("+++ ") or line.startswith("--- "):
            current = line[6:] if line[4:6] in ("a/", "b/") else line[4:]
            block, section = False, ""
            continue
        if line.startswith("@@"):
            block = False
            continue
        body = line[1:] if line[:1] in "+- " else line
        if body.startswith("## "):
            section = body.strip()
        if body.strip().startswith("```"):
            block = body.strip() == "```check" or (block and body.strip() != "```")
        sign = line[:1]
        name = current.rsplit("/", 1)[-1]
        if sign == "+" and (re.match(r"\s*Floor:", body) or re.match(r"\s*Check:\s*none", body)):
            return "%s adds `%s`" % (name, body.strip()[:80])
        if sign != "-":
            continue
        if name == "commands.md":
            key = body.split(":", 1)[0].strip()
            if key in CHECK_KEYS or key == "Floor" or key.startswith("Story "):
                return "commands.md changes `%s`" % body.strip()[:80]
        elif block or section == "## Done when" or re.match(r"\s*(Level|Acceptance):", body):
            return "%s removes `%s`" % (name, body.strip()[:80])
    return None


class Answers:
    """The answers of one run. handle(wake) returns True when the run can carry on."""

    repair_yes = False  # the person's `--repair`: one yes to one plan repair

    def __init__(self, driver, mode, policy):
        self.d, self.mode, self.policy = driver, mode, policy
        self.repair_yes = bool(getattr(driver, "repair_yes", False))
        self.path = driver.state / ("unattended-%s.json" % driver.feature)
        try:
            self.record = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.record = {}
        for key in ("assumptions", "repairs"):
            self.record.setdefault(key, [])

    def save(self):
        self.path.write_text(json.dumps(self.record, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    def note(self, line):
        print(redaction.text(line), flush=True)
        self.d.log(line)

    def git(self, *args):
        return subprocess.run(["git"] + list(args), cwd=str(self.d.top), stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True, encoding="utf-8", errors="replace")

    def handle(self, wake):
        stop = kind(wake)
        if stop == "repair" and self.repair_yes:  # said by the person in either mode, used once; the limits still hold
            self.repair_yes = False
            return self.repair(wake)
        who = answerer(self.mode, stop, self.policy)
        if who == "po":
            return self.assume(wake)
        if who == "allow":
            return self.repair(wake)
        if who == "person":
            return self.person(stop, wake)
        return False

    def person(self, stop, wake):
        """A person at a terminal answers a question or approves a plan repair; without one the run ends and says so."""
        if stop == "question":
            found = ASKED.match(wake.line[len("STOP"):].strip() if wake.line.startswith("STOP") else wake.text)
            if not found:
                return False
            ticket, question, rel = found.groups()
            answer = decisions.ask(self.mode, question, "Ticket %s asks you. Answer to continue or press Enter to pause." % ticket)
            return bool(answer) and self.write(rel, ticket, answer, "Answered by the person: ")
        if stop == "repair":
            answer = decisions.ask(self.mode, "Let the planner repair the plan? Type yes to continue.", wake.text)
            return answer.lower() == "yes" and self.repair(wake)
        return False

    def write(self, rel, ticket, text, by):
        return write_answer(self.d.top, self.d.feature, rel, ticket, text, by)

    # -- ask-user: the product owner's answer is final

    def assume(self, wake):
        found = ASKED.match(wake.line[len("STOP"):].strip() if wake.line.startswith("STOP") else wake.text)
        if not found:
            return False
        ticket, question, rel = found.groups()
        if not (self.d.top / rel).is_file():
            return False
        earlier = self.d.state / ("flow-ask-%s.txt" % self.d.feature)
        advice = earlier.read_text(encoding="utf-8", errors="replace") if earlier.is_file() else "(none saved)"
        prompt = ("You are the product owner of the feature `%s`. This run is unattended: no person can answer. "
                  "Ticket %s (%s) stopped on a question for the user:\n\n%s\n\nYour earlier advice:\n\n%s\n\n"
                  "Read the plan's spec.md and the ticket, then make the final call yourself: pick the option that "
                  "best fits the spec, the smallest and easiest to undo when in doubt. Reply with `## Answer` and one "
                  "short paragraph that states the choice and why, then a last line `ANSWER: GIVEN`. Only when no "
                  "choice is safe without the user, end with `ANSWER: USER` instead."
                  % (self.d.feature, ticket, rel, question, advice[-4000:]))
        self.d.mark("ask")
        reply = self.d.start_all([("flow-po", prompt)])[0]
        if engineering.marked(reply):
            return False
        answer = reply.rpartition("## Answer")[2].strip() if "## Answer" in reply else reply.strip()
        lines = [line for line in answer.splitlines() if line.strip()]
        if not lines or lines[-1].strip() != "ANSWER: GIVEN":
            return False
        text = redaction.text(" ".join(" ".join(lines[:-1]).split()))
        if not self.write(rel, ticket, text, "Assumed by the product owner in an unattended run (no person answered): "):
            return False
        self.record["assumptions"].append({"ticket": ticket, "question": question[:600], "answer": text[:1200]})
        self.save()
        self.note("ASSUMPTION %s %s" % (ticket, text[:300]))
        return True

    # -- a plan gap: repair the plan with no person

    def repair(self, wake):
        run = run_state.load(self.d.state / ("flow-%s.state" % self.d.feature))
        ticket = Path(run["ticket"]).stem if run.get("ticket") else (run.get("num") or "-")
        done = [item for item in self.record["repairs"]]
        limit = self.policy["repair_max"]
        if len(done) >= limit or any(item["ticket"] == ticket for item in done):
            self.note("REPAIR-SKIPPED %s %s" % (ticket, "this ticket had its unattended repair already" if
                                                 len(done) < limit else "%d repairs reached" % limit))
            return False
        why = " ".join(wake.text.split())[:300]
        text = "\n".join(self.d.checked(self.d.call("replan-prompt", "repair"))) + "\n"
        text += "\nFor a successful engineering report end with STATUS: done, EVIDENCE: <proof> and PLAN: READY."
        from skywrights.commands.run_loop import Wake
        baseline = engineering.plan_key(self.plan_rel(), repair=True)
        revision = self.git("rev-parse", "HEAD").stdout.strip()
        rounds, report = 0, ""
        while True:
            rounds += 1
            self.d.mark("repair")
            replies = self.d.start_all([("feature-planner", text + (("\n\nrepair-check said:\n" + report) if report else ""))])
            if any(engineering.marked(reply) for reply in replies):
                self.d.checked(self.d.call("verdict", str(self.save_reply(replies[0]))))
            if self.git("rev-parse", "HEAD").stdout.strip() != revision:
                raise Wake("stop", "Repair agent committed changes. Inspect the preserved checkout.")
            report = "\n".join(self.d.checked(self.d.call("repair-check")))
            if report.startswith("OK"):
                break
            if rounds >= 2:
                self.note("REPAIR-REFUSED %s repair-check still blocked: %s" % (ticket, " ".join(report.split())[:300]))
                return self.undo(False)
        plan = self.plan_rel()
        sha = run_state.load(self.d.state / ("flow-%s.state" % self.d.feature)).get("repair_sha") or "HEAD"
        # Whole files as context: whether a changed line is inside a ```check block or `## Done when` depends on
        # lines a default 3-line hunk leaves out.
        diff = self.git("diff", "--unified=1000000", sha, "--", plan).stdout
        bad = relaxes(diff, self.d.feature)
        if bad:
            self.note("REPAIR-REFUSED %s %s" % (ticket, bad))
            return self.undo(False)
        if engineering.plan_key(plan, repair=True) != baseline:
            raise Wake("ask-user", self.propose(plan))
        self.git("add", "-A", "--", plan)
        committed = self.git("commit", "-q", "-m", "plan(%s): repair the plan" % self.d.feature, "--", plan)
        if committed.returncode != 0:
            self.note("REPAIR-REFUSED %s cannot commit the repair: %s" % (ticket, " ".join(
                (committed.stderr or committed.stdout).split())[:300]))
            return self.undo(False)
        self.record["repairs"].append({"ticket": ticket, "why": why})
        self.save()
        self.note("REPAIR-UNATTENDED %s %s" % (ticket, why))
        return True

    def propose(self, plan):
        """A repair that changes approved inputs waits for the person: save it as a patch and restore the approved
        plan, so a plain resume still runs the plan that was approved."""
        from skywrights.commands import drive_spawn
        self.git("add", "-A", "--", plan)
        patch = self.git("diff", "--cached", "--binary", "HEAD", "--", plan).stdout
        self.git("reset", "-q", "--", plan)
        path = self.d.state / ("repair-%s.patch" % self.d.feature)
        drive_spawn.write_private(path, patch)
        self.undo(False)
        rel = os.path.relpath(path, self.d.top).replace(os.sep, "/")
        self.note("REPAIR-PROPOSED %s" % rel)
        return (engineering.APPROVAL_PREFIX + " The proposed plan repair changes approved inputs, so it was not "
                "applied: it is saved in %s. To keep the approved plan, resume as before. To accept the repair, run "
                "git apply %s, commit it, then review it with skywrights run --resume %s --amend --dry-run and "
                "approve its digest with --amend --approve." % (rel, rel, self.d.feature))

    def save_reply(self, text):
        from skywrights.commands import drive_spawn
        path = self.d.state / ("flow-repair-%s.txt" % self.d.feature)
        drive_spawn.write_private(path, text)
        return path

    def plan_rel(self):
        return "%s/%s" % ((envvars.get("dir", environ=self.d.environ) or "plans").strip("/"), self.d.feature)

    def undo(self, result):
        """Leave the plan as it was: the person who picks the run up sees the stop, not a half repair."""
        plan = self.plan_rel()
        self.git("checkout", "--", plan)
        self.git("clean", "-fdq", "--", plan)
        return result


def from_driver(driver):
    """The answers for this run's mode (ci with SKYWRIGHTS_UNATTENDED=1, else interactive); ValueError names a bad setting."""
    ci = (driver.environ.get("SKYWRIGHTS_UNATTENDED") or "") == "1"
    return Answers(driver, decisions.Mode.CI if ci else decisions.Mode.INTERACTIVE, settings(driver.environ))


def saved_reason(top, feature):
    """The reason text of the STOP line the last run saved in its result file, or ''."""
    from skywrights.commands import drive_result

    try:
        saved = json.loads(drive_result.path(Path(top) / run_state.STATE_DIR, feature).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        saved = None
    line = saved.get("line", "") if isinstance(saved, dict) else ""
    return line[len("STOP"):].strip() if line.startswith("STOP") else ""


def repair_pending(top, feature):
    """`run --resume <feature> --repair`: the person's yes to the plan repair the last run stopped on. ValueError says
    why no repair is waiting. The run then repairs once, with the same limits as an unattended repair."""
    if not GAP.search(saved_reason(top, feature)):
        raise ValueError("no plan gap is waiting for a repair: --repair follows a stop that said the plan needs one")


def answer_pending(top, feature, text):
    """`run --resume <feature> --answer TEXT`: write the person's answer to the question the last run stopped on, as a
    committed `## Consulted (user)` section of that ticket. ValueError says why there is nothing to answer."""
    reason = saved_reason(top, feature)
    found, waiting = ASKED.match(reason), WAITING.search(reason)
    if found:
        ticket, _, rel = found.groups()
    elif waiting:
        where = Path(top, waiting.group(1)).resolve()
        if not where.is_relative_to(Path(top).resolve()):
            raise ValueError("the question's ticket is not in this checkout: " + waiting.group(1))
        rel, ticket = where.relative_to(Path(top).resolve()).as_posix(), where.stem
    else:
        raise ValueError("no question is waiting for an answer: --answer follows a stop that asked you")
    if not text.strip():
        raise ValueError("--answer needs text")
    if not write_answer(top, feature, rel, ticket, text, "Answered by the person: "):
        raise ValueError("could not commit the answer to " + rel)
    return ticket


def listed(state_dir, feature):
    """(assumptions, repairs) recorded for the result file."""
    try:
        record = json.loads((Path(state_dir) / ("unattended-%s.json" % feature)).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return [], []
    return record.get("assumptions", []), record.get("repairs", [])
