"""The checks of a build as an ordered pipeline: gate, floor guard, footprint, Done when, acceptance tests, test first.

Each check's `run(c)` takes the conductor (its paths, settings, state and log) and returns (failure source, report,
notes): source is None when it passes, the notes are for the reviewer. `run` stops at the first failure. `pipeline`
picks the checks of a build: the gate only with the gate on (a batch leaves it out: its gate runs once at HEAD), Done
when and test first only with the gate on. A checkpointed gate leaves the full gate and Done when to the checkpoint.
"""

import json
import re
import shlex

from skywrights.conductor import escalate, gateskip, footprint, ruledchecks
from skywrights.conductor.testfirst import TestFirst
from skywrights.verify import checks, execution, gate, proof
from skywrights.plan import tickets
from skywrights.infra import envvars, git
from skywrights.conductor.errors import Stop
from skywrights.conductor.policy import engineering
from skywrights.conductor.revisions import changed_files
from skywrights.conductor.store import NOTE_SEP


def _folder(c):
    """The folder c's checks run in (a Workspace's folder); None: the working folder."""
    return getattr(c, "folder", None)


def _at(c, path):
    """path under c's folder, for a file read; unchanged without a folder."""
    return path if _folder(c) is None or path.is_absolute() else _folder(c) / path


def run_gate(c, quick, changed, *, log=True, base=None):
    """Run the selected checks in this worktree. Keep all lane attempt logs in the main tree."""
    folder = _folder(c)
    result = checks.gate(c.scripts, c.feature, c.gate_timeout, quick=quick, cwd=folder, changed=changed,
                         log=c.log if log else None, base=base, archive_cwd=c.top if folder is not None else None,
                         require_evidence=getattr(c, "all", {}).get("test_evidence") == "required")
    for item in result.outcomes:
        if item.inconclusive:
            raise Stop("%s verification inconclusive: %s" % (item.key, item.inconclusive))
    return result


def record_gate(c, result, quick, sha):
    """The gate's pass in the run state, `<full|quick|build> <sha>` (build: a full gate with no Test command run)."""
    if result is None or not result.ok:
        c.st["gate_at"] = ""
        return
    kind = "quick" if quick else "full" if result.ran("Test") else "build"
    c.st["gate_at"] = "%s %s" % (kind, sha)


class Gate:
    def __init__(self, quick=None):
        self.quick = quick  # None: as c.gate_quick() says; True or False: always that

    def run(self, c):
        quick = c.gate_quick() if self.quick is None else self.quick
        changed = changed_files(c, c.get("base"))
        before = gateskip.candidate(c, changed)
        key, stamp = before
        reusable = stamp is not None
        green = gateskip.unchanged(c, key) if reusable and not quick else None
        if green:
            c.log("GATE-SKIP-UNCHANGED " + green[:12])
            c.st["gate_reused"] = green
            return None, "", []
        if not quick and (c.get("gate_green") or stamp is None):
            reason = "revision-or-commands-changed"
            if not key:
                reason = "dirty-checkout"
            elif stamp is None:
                reason = "unverified-inputs"
            elif stamp != c.get("gate_inputs"):
                reason = "inputs-changed"
            c.log("GATE-RERUN " + reason)
        if c.get("gate_reused"):
            c.st["gate_reused"] = ""
        start = git.head(cwd=_folder(c))
        result = run_gate(c, quick, changed, base=c.get("base"))
        if getattr(c, "all", {}).get("delivery_id") and (git.head(cwd=_folder(c)) != start
                                                        or not git.is_clean(cwd=_folder(c))):
            raise Stop("the gate changed the checkout. Inspect the change before resuming")
        c.log("GATE-QUICK" if quick else "GATE-FULL")
        c.log("GATE-PASS" if result.ok else "GATE-FAIL")
        stable = result.ok and gateskip.record(c, before, changed)
        record_gate(c, result if stable else None, quick, start)
        escalate.after_gate(c, result.ok, quick)
        if not quick:
            c.st["gate_green"] = key if stable and reusable else ""
        if not result.ok:
            return "gate (quick)" if quick else "gate (full)", result.out, []
        # what passed, so a Done when check that only runs one of these again is not run a second time
        c.gate_passed = (start if stable else "", {item.command for item in result.outcomes if item.key in gate.KEYS or item.key == "Quick"})
        return None, "", []


class FloorGuard:
    def run(self, c):
        result = checks.floor_guard(c.scripts, c.feature, c.get("num"), c.get("base"), cwd=_folder(c),
                                    plan=c.get("plan_sha"))
        c.log("GUARD-PASS" if result.ok else "GUARD-FAIL")
        if not result.ok:
            return "floor guard", result.out, []
        warnings = [l for l in result.out.splitlines() if l.startswith("warning:")]
        return None, "", warnings[:1]


EXTRA = re.compile(r"^(?:[ \t]*[-*+][ \t]+)?\**Extra file:\**[ \t]*`?([^`\s]+)`?[ \t]*[-—:][ \t]*(\S.*)$", re.MULTILINE)


class Footprint:
    def run(self, c):
        patterns = footprint.touches(c.ticket_at_base())
        changed = changed_files(c, c.get("base"))
        c.log("CHANGED %s" % json.dumps(sorted(changed)[:200]))  # plan vs reality (skywrights/plan/reality.py) reads it
        if patterns is None:
            return None, "", []
        outside = [p for p in changed if not tickets.matches_sensitive(p, patterns)]
        if outside and getattr(c, "all", {}).get("approved_inputs"):
            c.log("FOOTPRINT-FAIL")
            raise Stop(engineering.APPROVAL + " Unapproved paths outside Touches: " + ", ".join(outside[:20]))
        declared = {}
        if len(outside) == 1 and not c.get("owner") and not getattr(c, "lane", 0) and not c.fast():
            try:
                answer = c.at(c.ticket()).read_text(encoding="utf-8").split("\n## Answer", 1)[1:]
            except OSError:
                answer = []
            declared = {path: why for path, why in EXTRA.findall("".join(answer))}
        if len(outside) == 1 and outside[0] in declared:
            c.log("FOOTPRINT-EXTRA")
            return None, "", ["the build changed one file outside the ticket's Touches line, and the builder named it "
                              "with a reason: `%s` (%s). judge whether the ticket really needed it; if not, that is a "
                              "finding" % (outside[0], declared[outside[0]].strip())]
        c.log("FOOTPRINT-FAIL" if outside else "FOOTPRINT-PASS")
        if not outside:
            return None, "", []
        return "footprint check", (
            "the build changed paths outside the ticket's `Touches:` line (%s): %s. tickets run side by side "
            "because their Touches do not overlap, so change only what Touches names. if the ticket cannot be done "
            "inside it, say so in the Answer and stop: the plan has to change, not the footprint. one file the ticket truly needs "
            "(a test that pins the old behaviour, a generator) may be named in the Answer as `Extra file: <path> - "
            "<why>`, when it is the only one"
            % (" ".join(patterns) or "empty", ", ".join(outside[:20]))), []


class DoneWhen:
    """Run the ticket's check block. Sets c.checks_ran, and the due_checks key when checks are deferred."""

    def run(self, c):
        try:
            found = proof.checks_in(c.ticket_at_base())
        except proof.ParseError as err:
            raise Stop("%s has a check block the conductor cannot read: %s" % (c.ticket_name(), err))
        c.checks_ran = bool(found)
        if not found:
            c.log("DONEWHEN-SKIP")
            return None, "", ["the conductor ran no Done when checks: the ticket has no check block"]
        head, passed = getattr(c, "gate_passed", ("", set()))
        same = []
        if passed and head == git.head(cwd=_folder(c)):
            same = [x for x in found if x.command.strip() in passed and x.exit == 0 and not x.prints and not x.needs]
        found = [x for x in found if x not in same]
        if same:
            c.log("DONEWHEN-GATE %d" % len(same))
        met = (["%d Done when check(s) only run what the gate just passed at this commit, so the conductor did not run "
                "them again: %s. count them as MET (conductor)" % (len(same), "; ".join("`%s`" % x.command for x in same))]
               if same else [])
        found, ruled = ruledchecks.split(c, found)
        deferred = []
        before = git.head(cwd=_folder(c)) if getattr(c, "all", {}).get("delivery_id") else None
        try:
            met += ruledchecks.run(c, ruled, cwd=_folder(c))
            if found:
                ok, report = proof.run_checks(found, c.gate_timeout, deferred, cwd=_folder(c))
        except proof.Inconclusive as issue:
            raise Stop("Done when verification of %s inconclusive: %s" % (c.ticket_name(), issue)) from issue
        if before and git.head(cwd=_folder(c)) != before:
            raise Stop("a Done when check changed the revision. Inspect the change before resuming")
        dirty = git.changes(cwd=_folder(c))
        if dirty:
            raise Stop("a Done when check of %s changed the working tree: %s. a check command must not change it"
                       % (c.ticket_name(), " ".join(dirty[:5])))
        if not found:
            return None, "", met
        c.log("DONEWHEN-PASS" if ok else "DONEWHEN-FAIL")
        if not ok:
            return "done when", report, []
        if not deferred:
            return None, "", met + ["the conductor ran %d Done when check(s) and all passed" % len(found)]
        c.log("DONEWHEN-DEFERRED %d" % len(deferred))
        c.st["due_checks"] = NOTE_SEP.join("deferred check, needs %s: `%s` (here: %s)" % (d.needs, d.command, got)
                                           for d, got in deferred)
        return None, "", met + [
            "the conductor ran %d Done when check(s): %d passed, and %d that need what this host lacks did "
            "not pass and are deferred, not met: %s. they go to the plan's followups.md. judge only what "
            "can be checked here, and mark each deferred check DEFERRED (conductor), never NOT MET"
            % (len(found), len(found) - len(deferred), len(deferred),
               "; ".join("`%s` (needs %s)" % (d.command, d.needs) for d, _ in deferred))]


def acceptance_advice(c, command):
    """Run the feature suite as evidence for a ticket reviewer."""
    before = git.head(cwd=_folder(c)) if getattr(c, "all", {}).get("delivery_id") else None
    result = checks.smoke(command, c.gate_timeout, cwd=_folder(c))
    if before and git.head(cwd=_folder(c)) != before:
        raise Stop("the advisory Acceptance command changed the revision")
    dirty = git.changes(cwd=_folder(c))
    if dirty:
        raise Stop("the Acceptance command of %s changed the working tree: %s. it must not change it"
                   % (c.feature, " ".join(dirty[:5])))
    c.log("ACCEPT-TICKET-%s %s" % ("PASS" if result.ok else "FAIL", command))
    return ["the conductor ran the acceptance tests (`%s`) after this ticket: they %s. tests for tickets not built "
            "yet may fail; a test for what this ticket delivers that fails is NOT MET. the last lines: %s"
            % (command, "pass" if result.ok else "fail",
               " ".join(gate.tail(result.out, 20).split())[:1500])]


class TicketAcceptance:
    """Run the acceptance tests the ticket's `Acceptance:` line maps to it, once the tester has committed them.

    The acceptance tests used to run only after the last ticket, so two tickets passed both reviews in the field
    while five of their own tests failed, and the failures came back at the very end as a new ticket and three
    more review rounds. A ticket whose header names its tests now has to turn them green before review, like its
    Done when checks: a failure goes back to the builder with the output. The builder cannot change the tests (the
    floor guard), so one it believes asks for something spec.md does not say goes to the product owner with
    `## Ask: po`; once the product owner rules a test wrong, the run is shown to the reviewer instead of blocking,
    and the tester changes the test at the end of the run. A missing file is advisory for the builder too.
    At managed completion the tester has finished, so every mapped command must run and pass."""

    def __init__(self, *, final=False):
        self.final = final

    def run(self, c):
        command = proof.acceptance_line(c.ticket_at_base())
        if not command:
            return None, "", []
        end = c.scheduler().end
        suite = end.acceptance_command()
        if not suite or end.tests_due():
            reason = ("the plan has no Acceptance command" if not suite else "the tester has no committed tests")
            if self.final:
                raise Stop("cannot verify mapped Acceptance for %s because %s" % (c.ticket_name(), reason))
            note = "skipped mapped command `%s` because %s" % (command, reason)
            c.log("ACCEPT-GATE-SKIP " + note)
            return None, "", [note]
        missing = self.missing_files(c, command, end.acceptance_folder())
        if missing:
            if self.final:
                raise Stop("mapped Acceptance paths are missing for %s: %s" % (c.ticket_name(), ", ".join(missing)))
            note = "skipped mapped command `%s` because these paths are missing: %s" % (command, ", ".join(missing))
            c.log("ACCEPT-GATE-SKIP " + note)
            return None, "", [note] + acceptance_advice(c, suite)
        before = git.head(cwd=_folder(c)) if c.all.get("delivery_id") else None
        result = checks.smoke(command, c.gate_timeout, cwd=_folder(c))
        if before and git.head(cwd=_folder(c)) != before:
            raise Stop("the ticket Acceptance command changed the revision")
        dirty = git.changes(cwd=_folder(c))
        if dirty:
            raise Stop("the Acceptance line of %s changed the working tree: %s. it must not change it"
                       % (c.ticket_name(), " ".join(dirty[:5])))
        if not result.timed_out and (issue := execution.problem(result.out, success=result.ok)):
            raise Stop("Acceptance verification of %s inconclusive: %s" % (c.ticket_name(), issue))
        if result.ok:
            c.log("ACCEPT-GATE-PASS " + command)
            return None, "", ["the conductor ran this ticket's acceptance tests (`%s`) and they pass" % command]
        tail = gate.tail(result.out, 40)
        if not self.final and c.get("num") in c.all.get("accept_ruled", "").split():
            c.log("ACCEPT-GATE-REFERRED " + command)
            return None, "", ["this ticket's acceptance tests (`%s`) still fail, and the product owner ruled at least "
                              "one of them wrong in this ticket (see its Consulted section): the tester changes those "
                              "at the end of the run. a failure the ruling does not cover is NOT MET. the last lines: %s"
                              % (command, " ".join(tail.split())[:1500])]
        c.log("ACCEPT-GATE-FAIL Blocking failure in `%s`. See the ticket findings." % command)
        report = ("the acceptance tests this ticket's `Acceptance:` line maps to it fail: `%s`. the tester wrote "
                  "them from spec.md, so make them pass; you cannot change them. if one asks for something "
                  "spec.md does not say, add `## Ask: po` naming the test and the spec line, and stop. the last "
                  "lines:\n\n%s" % (command, tail))
        return "acceptance tests", report, []

    @staticmethod
    def missing_files(c, command, folder):
        """The words of command that name a path under the acceptance folder (a pytest `::test` suffix dropped) and
        that do not exist in the ticket's folder."""
        try:
            words = shlex.split(command)
        except ValueError:
            return []
        top = git.toplevel(cwd=_folder(c))
        if top is None:
            return []
        found = []
        for word in words:
            path = word.split("::", 1)[0]
            if path.startswith(folder) and path != folder and not (top / path).exists():
                found.append(path)
        return found


def ticket_behavior(*, final=False):
    """Checks owed by a ticket, which may run on its build or at the full checkpoint."""
    return {"done-when": DoneWhen(), "ticket-acceptance": TicketAcceptance(final=final)}


def required(c, gate=True):
    """Ordered build checks due at the effective cadence, regardless of scheduler or flow template."""
    checkpoint = c.checkpointing() and envvars.get("gate_full") != "1"  # careful gates every ticket in full
    found = {}
    if gate and c.gate_on and (not checkpoint or c.has_quick()):
        found["gate"] = Gate(quick=True) if checkpoint else Gate()
    found.update({"floor-guard": FloorGuard(), "footprint": Footprint()})
    if c.gate_on:
        if not checkpoint:
            found.update(ticket_behavior())
        found["test-first"] = TestFirst()
    return found


def pipeline(c, gate=True):
    """The checks of a build in their default order. A batch runs the gate separately."""
    return list(required(c, gate).values())


def run(c, found):
    """Run the checks in order: (source, report, []) for the first one that fails, else
    (None, "", the notes for the reviewer)."""
    notes = []
    for check in found:
        source, report, more = check.run(c)
        if source:
            return source, report, []
        notes.extend(more)
    return None, "", notes


def walk(c, gate=True):
    from skywrights.conductor.handlers import ticket_steps
    return ticket_steps.judge(c, gate)
