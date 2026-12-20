"""The review of a ticket, in its spec, quality or single pass: handed out, its verdict recorded, then judged."""

import os

from feature_flow.conductor.gatenote import gate_note
from feature_flow.conductor import block_routes, block_targets, contract, paired, review_history, role_events, scouts, stories
from feature_flow.infra import git, state
from feature_flow.plan import tickets
from feature_flow.conductor import guards
from feature_flow.conductor.errors import NoPhase, Stop
from feature_flow.conductor.phases import ask as ask_phase
from feature_flow.conductor.phases import specialty
from feature_flow.conductor.phases.base import Outcome, Phase, read_reply, review_notes, ticket_prompt
from feature_flow.conductor.policy import engineering, levels, review
from feature_flow.conductor.policy.review import FINDING
from feature_flow.conductor.replies import SECOND, section_after
from feature_flow.conductor.store import NOTE_SEP


def take_verdict(ws, what):
    """The verdict `verdict` recorded, cleared; a pass keeps its minor findings for the follow-ups.
    With none recorded, nothing changes: the session must run verdict first. what names the review's subject."""
    verdict = ws.get("verdict")
    if not verdict:
        raise NoPhase("no verdict recorded for the review of %s: save the reviewer's whole reply to a file and "
                      "run verdict <that file>%s, then next" % (what, ws.lane_word()))
    if verdict != "none":
        pair = ws.get("phase") == "review" and ws.get("review_pass") == "pair"
        label = "Combined verdict of the review pair" if pair else "Recorded review verdict"
        specialty.judged(ws, "pair_" + verdict if pair else verdict, label + " for " + what,
                         revision=ws.get("review_sha"))
    if verdict == "pass":
        ws.add_due("due_minors", ws.get("reply_minors").split(NOTE_SEP))
    if ws.get("review_conflict"):
        ws.st.root.pop(ws.st.key("review_conflict"), None)
    ws.st["verdict"] = ws.st["reply_minors"] = ""
    return verdict


def pair_verdict(found):
    """The one verdict of a pair review's two: a question wins, then a FAIL; PASS only when both passed; "" when the
    file does not hold both replies."""
    if len(found) != 2:
        return ""
    for word in found:
        if word.startswith("ask"):
            return word
    return "fail" if "fail" in found else "pass"


def checklist_failed(ws, lines, *, final):
    pending = set()
    if not final and any(review.ADVISORY_OWNER.fullmatch(line) for line in lines):
        graph = tickets.Graph(tickets.ticket_files(ws.at(tickets.ticket_folder(ws.plan))))
        current = ws.num("num")
        if not graph.dup and current in graph.order:
            pending = {graph.lab[n] for n in graph.order
                       if graph.stat[n] == "open" and current in graph.blk[n] and n != current}
    return any(review.unmet(line, pending=pending) for line in lines)


def record_verdict(ws, reply, final=False):
    """A paired review is submitted through its first assigned path. Parse each job independently."""
    if ws.get("review_conflict"):
        raise Stop("review conflict already recorded. Run next to address the retained findings")
    pair = stories.pair(ws) if final else ws.get("review_pass") == "pair"
    if not pair and paired.is_reply(ws, reply):
        raise Stop("stale paired review reply")
    if not pair and ws.get("verdict") in ("pass", "fail"):
        raise Stop("a verdict was already recorded for this review. Run next")
    parts, problem = paired.read(ws, reply) if pair else ([read_reply(reply)], "")
    text = "\n".join(parts)
    if pair and problem.startswith(paired.RETRY):
        engineering.guard(ws.all)
        return problem
    if text:
        review_history.save(ws, text, final=final)
    live = [line for part in parts for line in contract._live(part)]
    severities = {match[1].lower() for line in live if (match := FINDING.match(line))}
    blocker = "blocker" in severities
    unmet = checklist_failed(ws, live, final=final)
    serious = blocker or unmet or "major" in severities
    truncated = {index: complete for index, part in enumerate(parts)
                 if pair and (complete := engineering.completed_negative(part))}
    try:
        engineering.record(ws, [part for index, part in enumerate(parts) if index not in truncated], "reviewer")
    except Stop:
        if ws.get("phase") in ("review", "final"):
            for index, _ in enumerate(parts):
                role_events.returned(ws, rejected=index in truncated or bool(ws.all.get("engineering_error")),
                                     part=index)
        raise
    incomplete = next(iter(truncated)) if len(truncated) == 1 else None
    if incomplete is not None and not contract.review_problem(parts[1 - incomplete]):
        for index, _ in enumerate(parts):
            role_events.returned(ws, rejected=index in truncated, part=index)
        paired.hold(ws, parts, incomplete, truncated[incomplete])
        return paired.correction_notice(incomplete)
    if truncated:
        # Only a single truncated negative accompanied by a full reply has a correction path.
        engineering.record(ws, parts, "reviewer")
    replies = [contract.parse(part, "reviewer") for part in parts]
    problem = problem or next((r.problem for r in replies if r.problem), "")
    if not pair and not problem:
        problem = contract.review_problem(text, legacy_fail=True)
    if problem and any(line.rstrip() in ("REVIEW: FAIL", "STATUS: fail") for line in live):
        serious = True
    for index, part in enumerate(parts):
        role_events.returned(ws, rejected=bool(contract.review_problem(part) if pair else problem), part=index)
    every = [r.legacy.groups[0].lower() for r in replies if r.legacy]
    if problem and serious:
        # Persist a negative disposition before returning control. A second reply cannot
        # replace this assignment. The next transition applies normal rework policy.
        state.write_text(ws.findings_file, text.rstrip() + "\n", "findings")
        ws.st.update({"verdict": "fail", "review_conflict": ws.get("review_sha") or "1"})
        ws.save()
        ws.log("REVIEW-CONFLICT")
        raise Stop("review reply has an invalid verdict and retained unresolved findings. "
                   "Resume to address the recorded failure")
    found = "" if problem else pair_verdict(every) if pair else every[-1] if every else ""
    asked = 0 if problem and problem != "no review verdict" else max((r.level for r in replies), default=0)
    level = ws.num("level")
    if final:
        asked = 0  # the feature review has no ticket level to raise
    if asked > (level or 2):  # a ticket without a Level line already gets level 2 reviews or more
        ws.st["level"] = asked
        ws.st["level_note"] = levels.describe(asked, "a reviewer raised it")
        ws.st["level_raised"] = "1" if asked == 3 else ""
        notes = [n for n in ws.get("review_notes").split(NOTE_SEP) if n and not n.startswith("this ticket is level")]
        ws.st["review_notes"] = NOTE_SEP.join([ws.st["level_note"]] + notes)
        ws.log("LEVEL-RAISE")
    if (found == "pass" or (found and ws.all.get("delivery_id"))) and (blocker or unmet or (serious and (ws.all.get("delivery_id") or
            final or not review.may_defer_findings(ws.num("level"), ws.num("round"), ws.get("review_pass"))))):
        found = "fail"
    if found.startswith("ask"):
        role = found.split()[1]
        own = parts[every.index(found)]  # a pair's question is the asking reviewer's own
        question = section_after(own, "## Question") or "\n".join(own.splitlines()[-40:])
        if final:  # no ticket to pause: the fix ticket's builder asks
            found = "fail"
            text = ("The feature reviewer could not judge this without an answer from the %s:\n\n%s\n\nAsk it in "
                    "this ticket with `## Ask: %s`." % (role, question, role))
        else:
            ask_phase.Ask.write_part(ws, "question", question + "\n")
            found = "ask:" + role
    if found == "fail":
        state.write_text(ws.findings_file, text.rstrip("\n") + "\n", "findings")  # whole: the policy reads every line
    if found == "pass":
        source = "feature review" if final else "%s review" % ws.get("review_pass", "spec")
        story = stories.review(ws) if final else None
        findings = {}
        for index, part in enumerate(parts, 1):
            label = story[0] if story else source
            if pair:
                label += " reviewer %d" % index
            for line in contract._live(part):
                if FINDING.match(line):
                    finding = " ".join(line.split()[1:])
                    findings.setdefault(finding, {})[label] = None
        ws.st["reply_minors"] = NOTE_SEP.join("%d. %s (%s)" % (n, line, ", ".join(sources))
                                              for n, (line, sources) in enumerate(findings.items(), 1))
    ws.st["verdict"] = found or "none"
    ws.save()
    event = "VERDICT-%s" % (found or "none").upper()
    if found == "fail" and os.environ.get("FLOW_ROLE_DISPATCH") == "external":
        event += " " + role_events.identity(ws)
    ws.log(event)
    return "OK" if found else "RETRY " + (problem or "no review verdict")


class Review(Phase):
    name = "review"

    @classmethod
    def hand_out(cls, ws):
        ws.count_run()
        ws.st["phase"] = "review"
        ws.st["review_pass"] = ws.get("review_pass") or "spec"
        ws.st["review_attempt"] = ws.num("review_attempt") + 1
        ws.st["review_sha"] = git.head(cwd=ws.folder)
        if ws.get("review_pass") == "pair":
            paired.assign(ws)
        guards.mark_relay(ws, ws.st)
        ws.save()
        pair = " pair" if ws.get("review_pass") == "pair" and not ws.lane else ""
        return ws.emit("REVIEW %s %s %s%s%s" % (ws.ticket(), ws.get("num"), ws.get("base"), ws.lane_word(), pair))

    @classmethod
    def judge(cls, ws):
        ws.check_code()
        note = ws.undo_edit(ws.get("review_sha"), "reviewer", "a reviewer")
        if note and ws.get("verdict") != "fail":  # undo edits without discarding an unresolved failure
            ws.edit_retry(note, ws.num("review_attempt"), "the reviewer of %s kept changing files" % ws.ticket_name())
            return Outcome(cls.hand_out(ws))
        ws.st["edit_note"] = ""
        verdict = take_verdict(ws, ws.ticket_name())
        if verdict in ("pass", "fail") and block_targets.extra(ws):  # a Block Flow step's one more review
            if verdict == "fail" and ws.lane and ws.get("findings_for") != str(ws.lane):
                raise Stop("the review findings on file are not lane %d's: run verdict for this lane, then next %d"
                           % (ws.lane, ws.lane))
            line = block_targets.reviewed(ws, verdict, state.read_text(ws.findings_file, "findings") or "")
            return Outcome(line) if line else Outcome(ws.pass_ticket(), True)
        review_pass = ws.get("review_pass", "spec")
        raised = review_pass == "single" and ws.get("level_raised") == "1"  # a reviewer raised it to 3 in this pass
        ws.st["level_raised"] = ""
        if verdict == "pass" and (review_pass == "spec" or raised):
            ws.st["review_pass"] = "quality"
            ws.st["review_attempt"] = 0
            ws.st["spec_ok"] = "1"
            return Outcome(cls.hand_out(ws))
        if verdict == "pass":
            rerouted = block_routes.at(ws, "after_review")
            return Outcome(rerouted) if rerouted else Outcome(ws.pass_ticket(), True)
        if verdict.startswith("ask:"):
            return Outcome(ask_phase.Ask.hand_out(ws, "review", verdict[4:],
                                                  ask_phase.Ask.part(ws, "question")))
        if verdict == "fail":
            if ws.lane and ws.get("findings_for") != str(ws.lane):
                raise Stop("the review findings on file are not lane %d's: run verdict for this lane, then next %d"
                           % (ws.lane, ws.lane))
            findings = state.read_text(ws.findings_file, "findings") or ""
            source = {"quality": "quality review", "single": "single review",
                      "pair": "pair review"}.get(review_pass, "spec review")
            if not ws.all.get("delivery_id") and review.on_fail(ws.num("level"), ws.num("round"), review_pass, findings) == "followups":
                return Outcome(ws.pass_with_followups(source, findings), True)
            findings = block_routes.on_fail(ws, source, findings)
            return Outcome(ws.send_back(source, findings))
        if ws.num("review_attempt") >= ws.max_retries:
            raise Stop("no review verdict for %s after %d attempt(s)" % (ws.ticket_name(), ws.max_retries))
        return Outcome(cls.hand_out(ws))

    @classmethod
    def prompt(cls, ws):
        word = "review"
        if ws.get("review_pass") == "pair":
            notes = review_notes(ws) + block_targets.review_notes(ws) + [gate_note(ws, ws.get("review_sha"))]
            return (ticket_prompt(ws, "review-quality", notes + [
                        "a second reviewer checks the ticket's Done when and scope at the same time: do the quality "
                        "review only" + (", and probe the change as a hostile caller, as the guide says for level 3"
                                         if ws.num("level") == 3 else "")])
                    + "\n%s\n\n" % SECOND
                    + ticket_prompt(ws, "review", notes + [
                        "a second reviewer checks the code's quality at the same time: do the spec checklist only"]))
        if ws.get("review_pass") in ("quality", "single"):
            word = "review-" + ws.get("review_pass")
        return ticket_prompt(ws, word, review_notes(ws) + block_targets.review_notes(ws)
                             + [gate_note(ws, ws.get("review_sha"))])

    @classmethod
    def record(cls, ws, reply):
        return record_verdict(ws, reply)

    @classmethod
    def scout_questions(cls, ws):
        """A level 3 ticket's first review, never in a later round or after a question."""
        from feature_flow.conductor.handlers import ticket_agents

        if not ticket_agents.scouts_on(ws, "review") or ws.num("round") or ws.num("asks"):
            return []
        if ws.num("level") == 3 and ws.get("review_pass") in ("spec", "single", "pair") and ws.num("review_attempt") == 1:
            tasks = tickets.ticket_folder(ws.plan).as_posix()
            return scouts.review(ws.get("base"), tasks)
        return []
