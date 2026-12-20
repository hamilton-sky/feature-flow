"""Two independent reply files per paired review, bound to its revision and attempt."""

import hashlib
import json
import re
import secrets
from pathlib import Path

from feature_flow.conductor import contract
from feature_flow.conductor.errors import Stop
from feature_flow.conductor.policy import engineering
from feature_flow.infra import git


RETRY = "RETRY paired review reply"


def assign(ws):
    ws.st["review_jobs"] = " ".join((ws.get("review_sha"), secrets.token_hex(12), secrets.token_hex(12)))
    ws.st["verdict"] = ""
    ws.st["review_binding"] = ws.st["review_correction"] = ""


def paths(ws):
    """The same two paths survive a prompt reprint. A new handout always has new job IDs."""
    record = (ws.get("review_jobs") or "").split()
    if (len(record) != 3 or record[0] != ws.get("review_sha") or record[1] == record[2]
            or not all(re.fullmatch("[0-9a-f]{24}", job) for job in record[1:])):
        return []
    return [ws.state_file.with_name("prompt-%s-%s.reply" % (ws.feature, job)) for job in record[1:]]


def is_reply(ws, path):
    return bool(re.fullmatch(r"prompt-" + re.escape(ws.feature) + r"-[0-9a-f]{24}\.reply", Path(path).name))


def reject_outside_review(ws, path):
    if is_reply(ws, path) and ws.get("phase") not in ("review", "final"):
        raise Stop("stale paired review reply")


def _digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _plan(ws):
    plan = ws.plan
    return [ws.all.get("specialty_sha", ""), engineering.plan_key(plan), engineering.acceptance_key(plan)]


def bind(ws, parts, *, to_file):
    """Persist the ordered prompt hashes and plan identity for these two assigned jobs."""
    prompts = [_digest(part.strip("\n") + "\n") for part in parts]
    binding = [ws.get("review_jobs"), _plan(ws), prompts]
    old = ws.get("review_binding")
    if old and json.loads(old)[:3] != binding:
        raise Stop("the paired review prompts or plan changed after dispatch")
    if not old or (to_file and not json.loads(old)[3]):
        ws.st["review_binding"] = json.dumps([*binding, to_file])
        ws.save()


def hold(ws, parts, index, completed):
    """Save the only two hashes allowed on resubmission of this assignment."""
    if not ws.get("review_binding"):
        raise Stop("cannot recover a paired review without its original dispatched prompts")
    expected = [_digest(part) for part in parts]
    expected[index] = _digest(completed)
    ws.st["review_correction"] = json.dumps([index, expected])
    ws.save()


def correction_notice(index):
    return ("%s %d is missing its final REVIEW: FAIL line. Have the assigned reviewer add only that line "
            "to the same reply file, then resubmit the original pair." % (RETRY, index + 1))


def _check_binding(ws, jobs):
    raw = ws.get("review_binding")
    if not raw:
        return
    assigned, plan, prompts, file_prompts = json.loads(raw)
    if assigned != ws.get("review_jobs") or plan != _plan(ws):
        raise Stop("the paired review assignment or approved plan changed after dispatch")
    if file_prompts:
        for job, expected in zip(jobs, prompts):
            prompt = job.with_suffix(".md")
            if (prompt.is_symlink() or not prompt.is_file()
                    or hashlib.sha256(prompt.read_bytes()).hexdigest() != expected):
                raise Stop("a paired review prompt changed after dispatch")


def read(ws, submitted):
    """The first assigned filename submits the pair. Neither reply can supply the other job."""
    jobs = paths(ws)
    if ws.get("verdict"):
        raise Stop("a verdict was already recorded for this pair. Run next")
    if not jobs or git.head(cwd=ws.folder) != ws.get("review_sha"):
        raise Stop("missing or stale review assignment")
    correction = json.loads(ws.get("review_correction") or "null")
    retry = correction_notice(correction[0]) if correction else ""
    if Path(submitted).resolve() != jobs[0].resolve():
        raise Stop("submit the first assigned paired review reply file")
    _check_binding(ws, jobs)
    # Missing peers invalidate a pass but cannot erase findings or approval stops in a readable reply.
    parts, problem = ["", ""], ""
    for index, path in enumerate(jobs):
        try:
            if path.is_symlink() or not path.is_file() or (index and parts[0] and path.samefile(jobs[0])):
                problem = "save a separate reply for each assigned review job"
            else:
                parts[index] = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            problem = "cannot read both review replies"
    if problem:
        return parts, retry or problem
    if correction:
        index, expected = correction
        actual = [_digest(part.removesuffix("\n") if member == index else part)
                  for member, part in enumerate(parts)]
        if actual != expected:
            return [], retry
    for part in parts:
        problem = contract.review_problem(part)
        if problem:
            return parts, problem  # inspect engineering stops even when a verdict is missing
    return parts, ""
