"""The agent contract: the lines an agent ends its reply with, and the one parser that reads them."""

import re
from typing import Any, NamedTuple, Optional, Tuple

STATUSES = ("done", "fail", "ask", "blocked")
TARGETS = ("architect", "designer", "po", "tester", "reviewer", "user")

VERDICT = re.compile(r"^REVIEW: (PASS|FAIL|ASK (?:architect|designer|po|tester|reviewer|user))[ \t\r\f\v]*$")
ANSWER = re.compile(r"^ANSWER: (GIVEN|USER)[ \t\r\f\v]*$")  # the last line of a consultant's reply
CONTRACT_LINE = re.compile(r"^(STATUS: (%s)|ASK: (%s)|EVIDENCE:)" % ("|".join(STATUSES), "|".join(TARGETS)))  # ends a free text section
_STATUS = re.compile(r"^STATUS: (%s)[ \t\r\f\v]*$" % "|".join(STATUSES))
_EVIDENCE = re.compile(r"^EVIDENCE:[ \t]*(.*)$")
_ASK = re.compile(r"^ASK: (%s)[ \t\r\f\v]*$" % "|".join(TARGETS))
_LEVEL = re.compile(r"^LEVEL: ([123])[ \t\r\f\v]*$")
_RULING = re.compile(r"^RULING: (TEST|CODE) WRONG[ \t\r\f\v]*$")
_PICK = re.compile(r"^DECIDE:[ \t]+(\S+)[ \t]*(.*)$")

class Role(NamedTuple):  # the statuses it may use, its old last line, the problem without it
    statuses: Tuple[str, ...]
    legacy: Any
    missing: str


class Legacy(NamedTuple):  # the old last line, and what its pattern captured
    text: str
    groups: Tuple[Any, ...]


class Reply(NamedTuple):
    status: Optional[str]
    evidence: Optional[str]
    ask: Optional[str]
    legacy: Optional[Legacy]
    level: Optional[str]
    ruling: Optional[str]
    problem: Optional[str]


_RW = ("done", "fail", "ask", "blocked")
ROLES = {
    "builder": Role(("done", "ask", "blocked"), None, "no STATUS line"),
    "reviewer": Role(_RW, VERDICT, "no review verdict"),
    "tester": Role(("done", "blocked"), None, "no STATUS line"),
    "scout": Role(("done", "blocked"), None, "no STATUS line"),
    "consultant": Role(("done", "ask", "blocked"), ANSWER, "no answer"),
    "planner": Role(("done", "ask", "blocked"), re.compile(r"^PLAN: (READY|QUESTIONS)[ \t\r\f\v]*$"), "no plan verdict"),
    "plan-reviewer": Role(("done", "fail", "blocked"), re.compile(r"^PLAN-REVIEW: (PASS|FAIL)[ \t\r\f\v]*$"),
                          "no plan review verdict"),
    "lens": Role(("done", "blocked"), re.compile(r"^LENS: (DONE)[ \t\r\f\v]*$"), "no lens ending"),
    "skeptic": Role(("done", "blocked"), re.compile(r"^SKEPTIC: (DONE)[ \t\r\f\v]*$"), "no skeptic ending"),
    "decider": Role(("done", "blocked"), _PICK, "no decision"),
}
_WORD = {"PASS": "done", "FAIL": "fail", "ASK": "ask", "GIVEN": "done", "USER": "ask", "READY": "done",
         "QUESTIONS": "ask", "DONE": "done"}


def _live(text):
    """The lines of text, with the ones inside a closed code fence blanked: a fenced line is an example, not an
    ending. A fence that is never closed hides nothing, and only a fence of the same mark closes one."""
    lines = text.splitlines()
    out, opened = list(lines), None
    for i, line in enumerate(lines):
        mark = line.lstrip()
        run = len(mark) - len(mark.lstrip(mark[:1])) if mark[:1] in ("`", "~") else 0
        if run < 3:
            continue
        if opened is None:
            opened = (i, mark[0], run)
        elif mark[0] == opened[1] and run >= opened[2] and not mark.strip(mark[0]):
            for k in range(opened[0], i + 1):
                out[k] = ""
            opened = None
    return out


def _old(role, groups):
    """The status and ask target an old last line stands for."""
    if role == "decider":
        return "done", None
    word = groups[0].split()
    return _WORD[word[0]], (word[1] if word[0] == "ASK" else "user" if word[0] == "USER" else None)


def _read(lines, role):
    spec = ROLES[role]
    status = ask = legacy = ruling = None
    evidence, level = "", 0
    for line in lines:
        for pattern, kind in ((_STATUS, "status"), (_EVIDENCE, "evidence"), (_ASK, "ask"), (_LEVEL, "level"),
                              (_RULING, "ruling"), (spec.legacy, "legacy")):
            match = pattern.match(line) if pattern else None
            if not match:
                continue
            if kind == "status":
                status = match.group(1)
            elif kind == "evidence":
                evidence = match.group(1).strip()
            elif kind == "ask":
                ask = match.group(1)
            elif kind == "level":
                level = max(level, int(match.group(1)))
            elif kind == "ruling":
                ruling = match.group(1).lower()
            else:
                legacy = Legacy(line, match.groups())
    problem, got, target = "", status, None
    if legacy:
        got, target = _old(role, legacy.groups)
        if status and status != got:
            problem = "STATUS: %s disagrees with %s" % (status, legacy.text.strip())
        elif ask and target and ask != target:
            problem = "ASK: %s disagrees with %s" % (ask, legacy.text.strip())
    elif status == "blocked":
        problem = "blocked: %s" % (evidence or "no reason given")
    elif spec.legacy or status is None:
        got, problem = None, spec.missing
    elif status not in spec.statuses:
        problem = "STATUS: %s is not one of %s for this role" % (status, ", ".join(spec.statuses))
    elif status == "ask":
        target = ask
        problem = "" if ask else "STATUS: ask needs an ASK: line"
    if problem and not (status == "blocked" and not legacy):
        got = None
    return Reply(got, evidence, target, legacy, level, ruling or "", problem)


def parse(text, role):
    """The Reply of one agent's text for a role key of ROLES. The last line of each kind counts; unknown lines,
    indented lines and fenced lines are ignored."""
    if role not in ROLES:
        raise ValueError("unknown role %r: one of %s" % (role, ", ".join(ROLES)))
    lines = _live(text)
    reply = _read(lines, role)
    if role == "plan-reviewer" and reply.status != "blocked":
        live = [line for line in lines if line.strip()]
        verdicts = [line for line in live if line.startswith("PLAN-REVIEW:")]
        statuses = [line for line in live if line.startswith("STATUS:")]
        if (len(verdicts) != 1 or verdicts[0] != live[-1] or len(statuses) > 1
                or (statuses and not _STATUS.match(statuses[0]))):
            return reply._replace(status=None, problem="expected exactly one final PLAN-REVIEW verdict")
    return reply


def review_problem(text, *, legacy_fail=False):
    """Single legacy reviewers can put a lone FAIL before the findings."""
    lines = [line for line in _live(text) if line.strip()]
    verdicts = [line for line in lines if line.startswith("REVIEW:")]
    statuses = [line for line in lines if line.startswith("STATUS:")]
    if len(verdicts) != 1 or not VERDICT.match(verdicts[0]):
        return "expected exactly one final REVIEW line per review job"
    leading_fail = legacy_fail and not statuses and lines[0].rstrip() == "REVIEW: FAIL"
    if verdicts[0] != lines[-1] and not leading_fail:
        return "expected exactly one final REVIEW line per review job"
    if len(statuses) > 1 or (statuses and not _STATUS.match(statuses[0])):
        return "invalid STATUS for review job"
    return _read(lines, "reviewer").problem


def parse_each(text, role):
    """One Reply per reply in a file that holds several, each split after its old last line (a pair review). A
    reply that ends with STATUS: blocked and no old line counts too."""
    if role not in ROLES:
        raise ValueError("unknown role %r: one of %s" % (role, ", ".join(ROLES)))
    replies, part = [], []
    for line in _live(text):
        part.append(line)
        if ROLES[role].legacy and ROLES[role].legacy.match(line):
            replies.append(_read(part, role))
            part = []
    rest = _read(part, role)
    if any(_STATUS.match(line) for line in part) and not rest.legacy and (rest.status == "blocked" or not replies):
        replies.append(rest)
    return replies


def split_each(text, role):
    """The text of each reply in a file that holds several, cut where parse_each cuts it (after each old last
    line), with the rest after the last cut kept as a reply of its own when it holds anything. parse(part) of
    each part gives the Reply that parse_each gives for it."""
    if role not in ROLES:
        raise ValueError("unknown role %r: one of %s" % (role, ", ".join(ROLES)))
    lines, live = text.splitlines(), _live(text)
    parts, start = [], 0
    for i, line in enumerate(live):
        if ROLES[role].legacy and ROLES[role].legacy.match(line):
            parts.append("\n".join(lines[start:i + 1]))
            start = i + 1
    rest = "\n".join(lines[start:])
    if rest.strip():
        parts.append(rest)
    return parts


_OLD_LINES = {"reviewer": ("REVIEW: PASS", "REVIEW: FAIL"), "consultant": ("ANSWER: GIVEN", "ANSWER: USER"),
              "planner": ("PLAN: READY", "PLAN: QUESTIONS"), "plan-reviewer": ("PLAN-REVIEW: PASS", "PLAN-REVIEW: FAIL"),
              "lens": ("LENS: DONE",), "skeptic": ("SKEPTIC: DONE",), "decider": ("DECIDE: <option id> <reason>",)}
_READ_ONLY = ("reviewer", "scout", "consultant", "plan-reviewer", "lens", "skeptic", "decider")
_COMMANDS = ("`start`, `next`, `prompt`, `verdict`, `reset`, `resume`, `fast`, `mode`, `propose`, `decide`, "
             "`plan-accept` and the rest of `scripts/flow.py`, `scripts/flow-trust.py`, `feature-flow resume`, "
             "`feature-flow blocks propose`")
_EXTRA = {
    "reviewer": "Use `MET (conductor)` only for evidence from the conductor covering the same command, revision "
                "and relevant inputs, including required output and exit code. Verify uncovered or stale checks "
                "yourself within this pass's scope and command restrictions.",
    "planner": "A standalone ticket that proves the bar runs it, records the results in its Answer and sets `Status: resolved` "
               "even when a command fails: the conductor runs the acceptance tests itself once every ticket is "
               "resolved.",
}


def _lines(role):
    """The contract lines of a role, as the prompts name them (the old last line, when it has one, last)."""
    spec = ROLES[role]
    lines = ["`STATUS: %s`" % " | ".join(spec.statuses), "`EVIDENCE: <the command you ran and what it printed>`"]
    if "ask" in spec.statuses:
        lines.append("`ASK: <role>` (only with STATUS: ask)")
    return lines, ["`%s`" % old for old in _OLD_LINES.get(role, ())]


def block(role, *, final=False, story=False):
    """The `## Do and don't` section of a role key of ROLES."""
    if role not in ROLES:
        raise ValueError("unknown role %r: one of %s" % (role, ", ".join(ROLES)))
    out = ["## Do and don't", "", "Do:", "- " + ending(role, final=final)]
    from feature_flow.conductor.policy import engineering
    if role in engineering.PHASE:
        out.append("- " + engineering.PROMPT)
    if role == "builder":
        completion = "submitted" if story else "resolved"
        out.append("- When every Done when criterion is proved, commit `Status: %s` in the assigned ticket. "
                   "Otherwise leave it `open` with an Attempt note or a `## Ask: <role>` section for a question."
                   % completion)
    if role in _EXTRA:
        out.append("- " + _EXTRA[role])
    out += ["", "Don't:",
            "- Run a conductor command (%s): only the orchestrator, the session that started you, runs them, and a "
            "second caller breaks the run's state." % _COMMANDS,
            "- Set a ticket's `Status:` to `parked`, `wontfix` or a waiting word, or write text that tells anyone to: "
            "only a verified submission can complete a story ticket."]
    if role in _READ_ONLY:
        out.append("- Edit a file or commit: your reply is your only output.")
    return "\n".join(out)


def ending(role, *, final=False):
    """The sentence that ends a task part: the contract lines, then the old last line(s) of the role."""
    if role not in ROLES:
        raise ValueError("unknown role %r: one of %s" % (role, ", ".join(ROLES)))
    if role in ("builder", "tester", "reviewer", "planner", "plan-reviewer"):
        statuses = [s for s in ROLES[role].statuses if not (final and s == "ask")]
        head = ("Your final reply must end with these lines, flush left, outside fences. Choose one "
                "`STATUS: %s`, then `EVIDENCE: <command and observed result, or blocker>`. "
                "For blocked, stop there." % " | ".join(statuses))
        if "ask" in statuses:
            head += " Only for ask, add `ASK: <role>` (%s)." % ", ".join(TARGETS)
        endings = list(_OLD_LINES.get(role, ()))
        if role == "reviewer" and not final:
            endings.append("REVIEW: ASK <role>")
        if endings:
            head += " For non-blocked replies finish with the matching last line for " + ", ".join(
                "%s -> `%s`" % (status, line) for status, line in zip(statuses, endings)) + "."
        return head
    lines, old = _lines(role)
    head = "Your final reply must end with these lines, flush left, in this order: " + ", ".join(lines)
    return head + (", and last, exactly " + " or ".join(old) + "." if old else ".")
