"""Claim, verify and resolve one story ticket. A missing targeted check falls back to Test."""

from skywrights.conductor.errors import Stop
from skywrights.infra import git
from skywrights.plan import tickets
from skywrights.verify import checks, gate, proof, quick
from skywrights.conductor.revisions import changed_files
from skywrights.conductor import buildchecks, guards, stories


class Smoke:
    """The plan's Smoke command, run in the ticket's folder at the ticket's last commit."""

    def run(self, c):
        command = guards.smoke_command(c)
        if not command:
            return None, "", []
        result = checks.smoke(command, c.gate_timeout, cwd=getattr(c, "folder", None))
        if result.ok:
            return None, "", []
        text = result.out + ("\nsmoke test timed out after %d minutes\n" % c.gate_timeout if result.timed_out else "")
        return "smoke", "the smoke test fails with this ticket's commits. command: %s\n\n%s" % (
            command, gate.tail(text)), []


def transition(ws, before, after):
    path = ws.at(ws.ticket())
    if path.is_symlink() or tickets.status(path) not in before or not git.is_clean(cwd=ws.folder):
        raise Stop("cannot mark %s %s. Inspect its status and working tree" % (ws.ticket_name(), after))
    original = path.read_bytes()
    tickets.set_status(path, after)
    message = "chore(%s): %s %s" % (ws.feature, ws.get("num"), after)
    if git._git("commit", "--only", "-q", "-m", message, "--", ws.ticket(), cwd=ws.folder, check=False).returncode:
        path.write_bytes(original)
        raise Stop("could not commit %s for %s" % (after, ws.ticket_name()))
    return git.head(cwd=ws.folder)


def claim(ws):
    """Use the session lock and its lane as the owner. Persist the claim before handing out any code work."""
    if not stories.active(ws):
        return
    story = stories.of(ws, ws.ticket())
    if not story:
        return
    name = story.name
    lane = str(ws.lane)
    owner = "story_lane." + name
    if ws.all.get(owner, lane) != lane:
        raise Stop("story %s is already assigned to lane %s" % (name, ws.all[owner]))
    held = ws.get("story_claim")
    if (held and tickets.status(ws.at(ws.ticket())) == "claimed"
            and git.is_ancestor(held, "HEAD", cwd=ws.folder)):  # the fix call after the red call: still claimed
        return
    sha = transition(ws, ("open", "ready-for-agent"), "claimed")
    if owner not in ws.all:
        ws.all[owner] = lane
        ws.log("STORY-BUILD %s %d" % (name, len(story.numbers)))
        ws.log("STORY-CLAIM %s %s" % (name, lane))
    ws.st.update({"story_name": name, "story_claim": sha})
    ws.log("TICKET-CLAIM %s %s %s" % (name, lane, sha))


def validate(ws, status):
    """An agent may submit its own ticket or return it open. Only the conductor resolves it."""
    name = ws.get("story_name")
    sha = ws.get("story_claim")
    head = git.head(cwd=ws.folder)
    if (not sha or ws.all.get("story_lane." + name) != str(ws.lane)
            or not git.is_ancestor(sha, head, cwd=ws.folder)):
        raise Stop("missing or stale story claim for %s. Inspect the claim before resuming" % ws.ticket_name())
    if status not in ("claimed", "open", "submitted"):
        raise Stop("%s must be submitted for verification. Only the conductor resolves story tickets" % ws.ticket_name())
    path = proof.repo_relative(ws.ticket(), cwd=ws.folder)
    directory = path.rsplit("/", 1)[0] + "/"
    if any(p.startswith(directory) and p != path for p in git.changed_paths(sha, head, ws.folder)):
        raise Stop("a story builder changed another ticket. Restore it before resuming")
    return head


def verify(ws, head):
    source, report, notes = Smoke().run(ws)
    if not source:
        rule = tickets.commands_value(ws.at(ws.commands), "Quick")
        targeted = ws.has_quick() and not (quick.has(rule) and quick.unmatched(
            rule, changed_files(ws, ws.get("base")), ws.folder))
        if not targeted:
            if not tickets.commands_value(ws.at(ws.commands), "Test").strip():
                raise Stop("story verification needs a Test command when Quick cannot run")
            ws.log("STORY-TEST-FALLBACK " + ws.get("story_name"))
            source, report, notes = buildchecks.Gate(quick=False).run(ws)
        if not source:
            source, report, notes = buildchecks.walk(ws, gate=targeted)
    if git.head(cwd=ws.folder) != head or not git.is_clean(cwd=ws.folder):
        raise Stop("story checks changed the submitted revision. Inspect the checkout before retrying")
    if source:
        ws.log("TICKET-REJECT %s" % ws.get("story_name"))
    return source, report, notes


def resolve(ws, head):
    if git.head(cwd=ws.folder) != head:
        raise Stop("story submission changed after verification")
    sha = transition(ws, ("submitted",), "resolved")
    ws.log("TICKET-VERIFIED %s %s" % (ws.get("story_name"), sha))
