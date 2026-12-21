"""What drive does by itself when nobody can answer (SKYWRIGHTS_UNATTENDED=1): one policy per WAKE reason.

    SKYWRIGHTS_ON_ASK_USER=stop|po    po: the product owner's answer is final. drive asks flow-po for the final call, writes
                                it under `## Consulted (user)` marked as an unattended assumption, commits it, logs
                                `ASSUMPTION <ticket> <answer>` and carries on. A PO that still says USER stops the run.
    SKYWRIGHTS_ON_REPAIR=stop|allow   allow: a ticket stopped by a plan gap (it stayed unresolved after its attempts, or the
                                conductor says to fix the plan) gets a plan repair with no person: the feature-planner
                                repairs the plan, `repair-check` must say OK (one more round on BLOCKED), and the
                                repair must not relax a check. It is committed as `plan(<feature>): repair the plan`,
                                logged `REPAIR-UNATTENDED <ticket> <why>`, and the gate, floor guard and reviews run on
                                the rebuild as always. At most 3 (REPAIR_MAX) per run and one per ticket.
    a re-plan always needs a person: there is no setting for it.

Every default is `stop`, so a run does no more on its own than it was allowed. What was done is kept in
.skywrights/state/unattended-<feature>.json and listed in the result file (`assumptions`, `repairs`).
"""

import hashlib
import json
import re
import subprocess
from pathlib import Path

from skywrights.infra import envvars, redaction
from skywrights.infra import state as run_state
from skywrights.conductor.policy import engineering

POLICIES = {"SKYWRIGHTS_ON_ASK_USER": ("stop", "po"), "SKYWRIGHTS_ON_REPAIR": ("stop", "allow")}
REPAIR_MAX = 3
ASKED = re.compile(r"^(\S+) asks you: (.*)\. answer it at the end of (\S+) under `## Consulted \(user\)`", re.S)
GAP = re.compile(r"is still unresolved after \d+ attempt|fix the plan \(replan-prompt repair\)")
CHECK_KEYS = ("Build", "Test", "Lint", "Smoke", "Quick", "Typecheck", "Security", "Acceptance", "Gate", "Sensitive",
              "Floorguard", "Rules", "Lanes", "Mode")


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
            "max_retries", "reviewers", "round_review", "base_gate", "gate_full", "fast", "batch", "health",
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


class Unattended:
    """The policies of one drive run. handle(wake) returns True when the run can carry on."""

    def __init__(self, driver, policy):
        self.d, self.policy = driver, policy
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
        if wake.text.startswith((engineering.APPROVAL, engineering.BLOCKED, engineering.INVALID)):
            return False
        if wake.reason == "ask-user" and self.policy["SKYWRIGHTS_ON_ASK_USER"] == "po":
            return self.assume(wake)
        if wake.reason in ("stop", "replan") and self.policy["SKYWRIGHTS_ON_REPAIR"] == "allow" and GAP.search(wake.text):
            return self.repair(wake)
        return False

    # -- ask-user: the product owner's answer is final

    def assume(self, wake):
        found = ASKED.match(wake.line[len("STOP"):].strip() if wake.line.startswith("STOP") else wake.text)
        if not found:
            return False
        ticket, question, rel = found.groups()
        path = (self.d.top / rel).resolve()
        if not path.is_file() or not path.is_relative_to(self.d.top.resolve()):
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
        if not text:
            return False
        with open(str(path), "a", encoding="utf-8") as out:
            out.write("\n## Consulted (user)\n\nAssumed by the product owner in an unattended run (no person "
                      "answered): %s\n" % text)
        self.git("add", "--", rel)
        done = self.git("commit", "-q", "-m", "chore(%s): %s unattended answer from the po" % (self.d.feature, ticket),
                        "--", rel)
        if done.returncode != 0:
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
        from skywrights.commands.drive import Wake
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
        diff = self.git("diff", sha, "--", plan).stdout
        bad = relaxes(diff, self.d.feature)
        if bad:
            self.note("REPAIR-REFUSED %s %s" % (ticket, bad))
            return self.undo(False)
        if engineering.plan_key(plan, repair=True) != baseline:
            raise Wake("ask-user", engineering.APPROVAL + " The proposed repair changes approved inputs.")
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
    """The policies when SKYWRIGHTS_UNATTENDED=1, else None; ValueError names a bad setting."""
    if (driver.environ.get("SKYWRIGHTS_UNATTENDED") or "") != "1":
        return None
    return Unattended(driver, settings(driver.environ))


def listed(state_dir, feature):
    """(assumptions, repairs) recorded for the result file."""
    try:
        record = json.loads((Path(state_dir) / ("unattended-%s.json" % feature)).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return [], []
    return record.get("assumptions", []), record.get("repairs", [])
