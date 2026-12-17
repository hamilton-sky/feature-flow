"""The checks of a build as an ordered pipeline: gate, floor guard, footprint, Done when, acceptance tests, test first.

Each check's `run(c)` takes the conductor (its paths, settings, state and log) and returns (failure source, report,
notes): source is None when it passes, the notes are for the reviewer. `run` stops at the first failure. `pipeline`
picks the checks of a build: the gate only with the gate on (a batch leaves it out: its gate runs once at HEAD), Done
when and test first only with the gate on. A checkpointed gate leaves the full gate and Done when to the checkpoint.
"""

import hashlib
import time
import json
import re
import shlex

from feature_flow.conductor import block_runtime, escalate, gateskip, lanes, ruledchecks
from feature_flow.verify import checks, execution, gate, proof
from feature_flow.plan import commands, tickets
from feature_flow.infra import git, state
from feature_flow.conductor.errors import Stop
from feature_flow.conductor.policy import engineering
from feature_flow.conductor.revisions import changed_files
from feature_flow.conductor.store import NOTE_SEP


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
                         log=c.log if log else None, base=base, archive_cwd=c.top if folder is not None else None)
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
    def __init__(self, quick=None, *, all_paths=False):
        self.quick = quick  # None: as c.gate_quick() says; True or False: always that
        self.all_paths = all_paths

    def run(self, c):
        quick = c.gate_quick() if self.quick is None else self.quick
        changed = None if self.all_paths else changed_files(c, c.get("base"))
        before = gateskip.candidate(c, changed)
        key, stamp = before
        reusable = stamp is not None
        green = gateskip.unchanged(c, key) if reusable and not quick else None
        if green:
            c.log("GATE-SKIP-UNCHANGED " + green[:12])
            c.st["gate_reused"] = green
            return None, "", []
        if c.get("gate_reused"):
            c.st["gate_reused"] = ""
        start = git.head(cwd=_folder(c))
        result = run_gate(c, quick, changed, base=c.get("base"))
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
                                    plan=c.get("plan_sha"), approved_flow=block_runtime.approved_flow_path(c))
        c.log("GUARD-PASS" if result.ok else "GUARD-FAIL")
        if not result.ok:
            return "floor guard", result.out, []
        warnings = [l for l in result.out.splitlines() if l.startswith("warning:")]
        return None, "", warnings[:1]


EXTRA = re.compile(r"^(?:[ \t]*[-*+][ \t]+)?\**Extra file:\**[ \t]*`?([^`\s]+)`?[ \t]*[-—:][ \t]*(\S.*)$", re.MULTILINE)


class Footprint:
    def run(self, c):
        patterns = lanes.touches(c.ticket_at_base())
        changed = changed_files(c, c.get("base"))
        c.log("CHANGED %s" % json.dumps(sorted(changed)[:200]))  # plan vs reality (feature_flow/plan/reality.py) reads it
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
        try:
            met += ruledchecks.run(c, ruled, cwd=_folder(c))
            if not found:
                return None, "", met
            ok, report = proof.run_checks(found, c.gate_timeout, deferred, cwd=_folder(c))
        except proof.Inconclusive as issue:
            raise Stop("Done when verification of %s inconclusive: %s" % (c.ticket_name(), issue)) from issue
        dirty = git.changes(cwd=_folder(c))
        if dirty:
            raise Stop("a Done when check of %s changed the working tree: %s. a check command must not change it"
                       % (c.ticket_name(), " ".join(dirty[:5])))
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
    result = checks.smoke(command, c.gate_timeout, cwd=_folder(c))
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
    and the tester changes the test at the end of the run. A mapped file the tester never wrote (it named the file
    another way, or tested nothing of the story) blocks nothing either: the builder could not fix that."""

    def run(self, c):
        command = proof.acceptance_line(c.ticket_at_base())
        if not command:
            return None, "", []
        end = c.scheduler().end
        suite = end.acceptance_command()
        if not suite or end.tests_due():
            reason = ("the plan has no Acceptance command" if not suite else "the tester has no committed tests")
            note = "skipped mapped command `%s` because %s" % (command, reason)
            c.log("ACCEPT-GATE-SKIP " + note)
            return None, "", [note]
        missing = self.missing_files(c, command, end.acceptance_folder())
        if missing:
            note = "skipped mapped command `%s` because these paths are missing: %s" % (command, ", ".join(missing))
            c.log("ACCEPT-GATE-SKIP " + note)
            return None, "", [note] + acceptance_advice(c, suite)
        result = checks.smoke(command, c.gate_timeout, cwd=_folder(c))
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
        if c.get("num") in c.all.get("accept_ruled", "").split():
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


class TestFirst:
    """For a `Test first: yes` ticket, prove a test-only commit failed the Test command. The branch to go
    back to is saved under the restore key while HEAD is detached. With a `Quick:` line it tries Quick first,
    which only has to see the new test fail, and runs the whole Test command only when Quick does not."""

    def run(self, c):
        if not proof.wants_test_first(c.ticket_at_base()):
            return None, "", []
        if kept(c):
            return None, "", []
        document = commands.optional(_at(c, c.commands))
        test = document.value("Test")
        if not test:
            c.log("TESTFIRST-SKIP")
            return None, "", ["the conductor did not check test first: commands.md has no Test command"]

        def remember(value):
            c.st["restore"] = value
            c.save()
        quick = document.value("Quick")
        began = time.monotonic()
        try:
            options = dict(plan_revision=c.get("plan_sha") or None, cwd=_folder(c))
            ok, text = False, ""
            if quick:
                fill = proof.quick_filler(quick, _at(c, c.plan), cwd=_folder(c)) if proof.quick.has(quick) else None
                ok, text = proof.test_first(c.get("base"), quick, _at(c, c.plan), c.gate_timeout, remember, fill=fill, **options)
                text = text.replace("the Test command", "the Quick command")
            if not ok and not (quick and fill and text != proof.SKIPPED):
                ok, text = proof.test_first(c.get("base"), test, _at(c, c.plan), c.gate_timeout, remember, **options)
        except proof.GitError as err:
            raise Stop("test first check of %s: %s" % (c.ticket_name(), err))
        c.log("TESTFIRST-TIME %d" % round(time.monotonic() - began))  # eval: how long proving test first takes
        c.log("TESTFIRST-PASS" if ok else "TESTFIRST-FAIL")
        if not ok:
            lost_start(c)
            same_again(c, text)
            return "test first", text, []
        if c.get("testfirst_seen"):
            c.st["testfirst_seen"] = ""
        return None, "", [text] if text else []


def kept(c):
    """True, with TESTFIRST-KEPT logged, for a ticket reopened after its test-first check passed in this run: the
    rebuild starts after its failing-test commit, so the check is not run again and keeps the pass."""
    base, num = c.get("base"), c.get("num")
    log_file = getattr(c, "log_file", None)  # a bare test handle has none
    text = state.read_text(log_file) if log_file else ""
    rows = state.parse_log(text) if text else []
    if not base or ("TESTFIRST-PASS", num) not in {(event, who) for who, event, _ in rows}:
        return False
    test = proof.test_commit(c.feature, num, cwd=_folder(c))
    if not (test and git.is_ancestor(test, base, cwd=_folder(c))):
        return False
    c.log("TESTFIRST-KEPT %s" % num)
    return True


def lost_start(c):
    """Stop when the ticket's own failing-test commit is at or before its base: a reset or an upgrade moved the
    base past it, so no rebuild can pass the check, and only the user can say where the ticket started."""
    base = c.get("base")
    test = proof.test_commit(c.feature, c.get("num"), cwd=_folder(c)) if base else None
    if test and git.is_ancestor(test, base, cwd=_folder(c)):
        c.log("TESTFIRST-LOST-START")
        raise Stop("%s's failing test commit %s is before where this build started (%s), so the test-first check "
                   "cannot see it. a reset or an upgrade moves the start like this. run `feature-flow resume %s %s`: "
                   "it starts the ticket again just before that commit, and the check still runs the test there"
                   % (c.ticket_name(), test[:10], base[:10], c.feature, c.get("num")))


def same_again(c, text):
    """Stop when the test-first check fails exactly as it did on the last build: another identical build would only
    spend an attempt. The user says where the ticket's work starts, or how to redo its test commit."""
    seen = hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]
    if c.get("testfirst_seen") != seen:
        c.st["testfirst_seen"] = seen
        return
    c.log("TESTFIRST-SAME")
    raise Stop("%s failed the test-first check the same way twice: %s ... another build would fail the same way. "
               "if the ticket's failing test commit is already there, run `feature-flow resume %s %s --from "
               "<the commit just before it>`; if it is not, add one by hand, then resume"
               % (c.ticket_name(), " ".join(text.split())[:300], c.feature, c.get("num")))


def ticket_behavior():
    """Checks owed by a ticket, which may run on its build or at the full checkpoint."""
    return {"done-when": DoneWhen(), "ticket-acceptance": TicketAcceptance()}


def required(c, gate=True):
    """Ordered build checks due at the effective cadence, regardless of scheduler or flow template."""
    checkpoint = c.checkpointing()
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


BUILT_IN = ("floor-guard", "footprint", "done-when", "ticket-acceptance", "test-first")
FLOOR = ("floor-guard", "footprint", "test-first")


def walk(c, gate=True):
    """The checks of a build as the program's ticket steps run them, in the document's order: (source, report,
    notes) as `run` returns them. gate=False leaves the gate out, as `pipeline` does. A ticket that would end
    without reaching the floor steps stops, whatever the document says."""
    from feature_flow.conductor import interpreter

    program = interpreter.program_for(c)
    if not program.ticket_steps:  # explore has no ticket loop: its built-in checks run as before
        return run(c, pipeline(c, gate))
    due = required(c, gate)
    explicit = {step["inputs"].get("check_id") for step in program.ticket_steps if step["type"] == "run_check"}
    missing = [name for name in ("done-when", "ticket-acceptance") if name in due and name not in explicit]
    ctx = {"stage": "judge", "due": due, "missing_behavior": missing, "notes": [], "approved": program.approved,
           "has_ticket_gate": any(s["type"] == "gate" and s["id"] == "quick-gate" for s in program.ticket_steps)}
    interpreter.walk(c, "ticket", ctx, program=program)
    if "failed" in ctx:
        return ctx["failed"][0], ctx["failed"][1], []
    for name in FLOOR:
        if name not in ctx.get("reached", ()):
            raise Stop("Block Flow ticket step %s was not reached" % name)
    if "gate" in due:
        raise Stop("Block Flow required ticket gate was not reached")
    return None, "", ctx["notes"]
