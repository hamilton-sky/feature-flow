"""Evidence that a resolved ticket passed through the conductor."""

from pathlib import Path

from skywrights.conductor import buildchecks, gateskip
from skywrights.conductor.errors import Stop
from skywrights.conductor.revisions import changed_files
from skywrights.infra import git
from skywrights.plan import commands, tickets
from skywrights.verify import proof

PARKED = ("parked", "wontfix")


def delivery_review_required(c):
    """The final review covers the original baseline across all approved amendments."""
    return bool(c.all.get("delivery_id"))


def start(c):
    if "completion_base" not in c.all:
        c.all["completion_base"] = c.all.get("specialty_sha") or git.commit_sha("HEAD") or ""


def record(c, number, revision):
    """Record a passed ticket at its serial/batch commit or its integrated lane revision."""
    c.all["ticket_pass." + number] = revision


def finished(c):
    """Check resolved tickets against the conductor's evidence before using their status."""
    if not c.state_file.exists():  # legacy first invocation through next, without start
        start(c)
    managed = []
    approved = "approved_inputs" in c.all
    baseline = "" if approved else c.all.get("completion_base", "")
    approved_plan = c.all.get("specialty_sha", "")
    head = git.head()
    ancestry = {}
    for path in tickets.ticket_files(tickets.ticket_folder(c.plan)):
        text = Path(path).read_text(encoding="utf-8").replace("\r\n", "\n")
        status = tickets.status_of_text(text)
        parked = approved and status in PARKED
        if status not in tickets.DONE and not parked:
            continue
        revision = c.all.get("ticket_pass." + tickets.number(path), "")
        # The approved plan showed it resolved at the delivery's baseline: earlier work, unchanged since.
        before = approved and tickets.number(path) in c.all.get("done_before", "").split()
        checked = approved_plan if parked else revision or (c.all.get("completion_base", "") if before else baseline)
        ancestor = ancestry.get(checked)
        if ancestor is None:
            ancestor = ancestry[checked] = bool(checked) and git.is_ancestor(checked, head)
        if ancestor:
            try:
                committed = git.show_text("%s:%s" % (checked, proof.repo_relative(path)))
            except RuntimeError:
                committed = ""
            if parked and tickets.status_of_text(committed) in PARKED:
                continue
            if not parked and text == committed:
                if revision:
                    managed.append(path)
                continue
        if parked:
            raise Stop("ticket %s was parked after plan approval. Reopen it or get approval for revised scope"
                       % tickets.name(path))
        raise Stop("ticket %s is resolved without completion evidence. Reopen it and resume so the conductor "
                   "can verify it and apply its required review" % tickets.name(path))
    return managed


def verify(c, paths):
    """Bind successful end-of-run verification to the clean revision and its current inputs."""
    if not c.gate_on:
        return
    previous = c.all.get("completion_verified")
    saved = {name: c.all.get(name) for name in ("num", "ticket", "base", "plan_sha", "due_checks")}
    base = c.all.get("completion_base", "")
    try:
        c.st["base"] = base
        head = git.head()
        changed = changed_files(c, base, head)
        per_ticket = {path: _ticket_commands(path) for path in paths}
        extra = [command for checks in per_ticket.values() for command in checks]
        before = gateskip.candidate(c, changed, extra=extra)
        completion_key, stamp = before
        if not completion_key:
            raise Stop("the checkout must be clean for final verification")
        if stamp is not None and previous == completion_key:
            return
        key, _ = gateskip.candidate(c, changed) if extra else before
        full = c.get("gate_at") in ("full " + head, "build " + head)
        contextual = commands.optional(c.at(c.commands)).checks or c.all.get("project_commands_sha")
        current = full and gateskip.current(c)
        if previous or not current or (contextual and not gateskip.unchanged(c, key)):
            c.st["num"] = "all"
            source, _, _ = buildchecks.Gate(quick=False).run(c)
            if source:
                raise Stop("the full gate failed at completion on revision %s. Inspect the gate log" % head[:12])
        for path, checks in per_ticket.items():
            if (not checks and not previous and current
                    and c.all.get("ticket_pass." + tickets.number(path)) == head):
                continue
            c.st.update({"ticket": path, "num": tickets.number(path), "base": head,
                         "plan_sha": "", "due_checks": ""})
            behavior = buildchecks.ticket_behavior(final=bool(c.all.get("delivery_id")))
            source, _, _ = buildchecks.run(c, behavior.values())
            if source:
                raise Stop("ticket %s failed %s on the current revision" % (tickets.name(path), source))
        c.st["base"] = base
        if gateskip.candidate(c, changed, extra=extra) != before:
            raise Stop("the completion checks changed the revision or their inputs. Inspect the checkout before retrying")
        c.all["completion_verified"] = completion_key if stamp is not None else "uncached"
    finally:
        for name, value in saved.items():
            if value is None:
                c.all.pop(name, None)
            else:
                c.st[name] = value


def _ticket_commands(path):
    text = Path(path).read_text(encoding="utf-8")
    try:
        checks = [check.command for check in proof.checks_in(text)]
    except proof.ParseError as err:
        raise Stop("%s has a check block the conductor cannot read: %s" % (tickets.name(path), err)) from err
    if acceptance := proof.acceptance_line(text):
        checks.append(acceptance)
    return checks
