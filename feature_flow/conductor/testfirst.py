"""Build-time test-first verification and the recorded historical proof for reopened tickets."""

import hashlib
import json
import re
import time
from pathlib import Path

from feature_flow.conductor.errors import Stop
from feature_flow.infra import git
from feature_flow.plan import commands
from feature_flow.verify import floorguard, proof


def _folder(c):
    return getattr(c, "folder", None)


def _at(c, path):
    return Path(_folder(c) or ".") / path


class TestFirst:
    """For a `Test first: yes` ticket, prove a test-only commit failed the Test command. The branch to go
    back to is saved under the restore key while HEAD is detached. With a `Quick:` line it tries Quick first,
    which only has to see the new test fail, and runs the whole Test command only when Quick does not."""

    def run(self, c):
        ticket = c.ticket_at_base()
        if not proof.wants_test_first(ticket):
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
        ledger = getattr(c, "all", c.st)
        required = ledger.get("test_evidence") == "required" or document.value("Test evidence").strip() == "required"
        key = "testfirst_red_" + c.get("num")
        cwd = _folder(c)
        plan = _at(c, c.plan)
        inputs = input_digest(c, document, ticket, required=required)
        accepted = kept(c, ledger.get(key), inputs, document, plan, cwd)
        if accepted:
            for command in dict.fromkeys((accepted, test)):
                ok, detail = proof.current_green(command, c.gate_timeout, cwd=cwd, required=required)
                if not ok:
                    c.log("TESTFIRST-GREEN-FAIL")
                    return "test first", detail, []
            c.log("TESTFIRST-KEPT " + c.get("num"))
            return None, "", ["the historical red proof still applies and the current Test command passes"]
        ledger.pop(key, None)
        origin = git.commit_sha(c.get("base"), cwd=cwd)

        def retain(sha, command):
            if proof.unchanged_tests(sha, plan, cwd):
                ledger[key] = json.dumps([origin, sha, git.head(cwd=cwd), inputs, digest(command)])
                c.save()
        began = time.monotonic()
        try:
            options = dict(plan_revision=c.get("plan_sha") or None, cwd=cwd, on_red=retain, required=required)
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


def digest(text):
    return hashlib.sha256(text.encode("utf-8", "surrogateescape")).hexdigest()


def input_digest(c, document, ticket, *, required=False):
    floor = document.value("Floorguard").strip()
    folder = Path(_folder(c) or ".")
    patterns = folder / floor
    floor_digest = hashlib.sha256(patterns.read_bytes()).hexdigest() if floor and patterns.is_file() else ""
    return digest(json.dumps([
        c.feature, c.get("num"), getattr(c, "all", {}).get("approved_inputs"), floor_digest,
        floorguard.frozen(ticket), document.value("Test"), document.value("Quick"),
        "required" if required else document.value("Test evidence"),
    ]))


def kept(c, record, inputs, document, plan, cwd):
    """Recover the red command only when both the red and accepted revisions are in the reopened history."""
    if not record or not c.get("base"):
        return ""
    try:
        origin, red, verified, approved, command = json.loads(record)
        revisions = (origin, red, verified)
        if not all(isinstance(sha, str) and re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", sha)
                   for sha in revisions):
            return ""
    except (ValueError, TypeError):
        return ""
    if approved != inputs or not all(git.is_ancestor(left, right, cwd=cwd) for left, right in (
            (origin, red), (red, verified), (verified, c.get("base")), (verified, "HEAD"))):
        return ""
    if not proof.unchanged_tests(red, plan, cwd):
        return ""
    quick = document.value("Quick")
    if proof.quick.has(quick):
        quick = proof.quick_filler(quick, plan, cwd=cwd)(red)
    return next((value for value in (document.value("Test"), quick) if value and digest(value) == command), "")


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
    seen = digest(re.sub(r", [0-9]+\.[0-9]{2}s\)", ")", text))[:16]
    if c.get("testfirst_seen") != seen:
        c.st["testfirst_seen"] = seen
        return
    c.log("TESTFIRST-SAME")
    raise Stop("%s failed the test-first check the same way twice: %s ... another build would fail the same way. "
               "if the ticket's failing test commit is already there, run `feature-flow resume %s %s --from "
               "<the commit just before it>`; if it is not, add one by hand, then resume"
               % (c.ticket_name(), " ".join(text.split())[:300], c.feature, c.get("num")))
