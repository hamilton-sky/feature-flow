"""The build of a ticket: handed to a builder, then judged by the check pipeline and the review policy."""

import re

from skywrights.conductor import lanes, prompts, scouts, step_context
from skywrights.verify import proof
from skywrights.plan import tickets
from skywrights.infra import git, state
from skywrights.conductor import block_routes, block_runtime, buildchecks, depth, guards, stories, storychecks, storylevel, testfirst
from skywrights.conductor.errors import Stop
from skywrights.conductor.phases import ask as ask_phase
from skywrights.conductor.phases import specialty
from skywrights.conductor.phases.base import Outcome, Phase, read_reply, ticket_prompt
from skywrights.conductor.policy import engineering, review
from skywrights.conductor.store import NOTE_SEP
from skywrights.infra.block_evidence import KEY


class Build(Phase):
    name = "build"

    @staticmethod
    def at_limit(ws, kind, cap, source, findings):
        """Reopen the rejected work before yielding a lane or stopping the run."""
        # Standalone builders mark their work resolved before checks. A terminal
        # rejection must not leave a completed prerequisite in the ticket graph.
        path = ws.at(ws.ticket())
        if tickets.status(path) in tickets.DONE:
            if not git.tracked_clean(cwd=ws.folder):
                raise Stop("cannot reopen rejected ticket with pending tracked edits")
            tickets.set_open(path)
            if not git.commit_file(ws.ticket(), "chore(%s): reopen %s at %s limit"
                                   % (ws.feature, ws.get("num"), kind), cwd=ws.folder):
                raise Stop("cannot commit reopened ticket at the %s limit" % kind)
            if ws.get("phase") == "review":
                ws.st["review_sha"] = git.head(cwd=ws.folder)
                ws.st["verdict"] = "fail"
                ws.save()
        if ws.lane and kind == "review" and ws.get("phase") == "review":
            # Another lane may overwrite the run-wide findings before the operator can inspect them.
            path = ws.state_file.with_name(ws.state_file.name + ".lane-%d.findings" % ws.lane)
            state.write_text(path, findings)
            ws.st.update({"review_blocked": "1", "verdict": "fail"})
            ws.save()
            ws.log("LANE-BLOCKED %d review limit" % ws.lane)
            return None  # the scheduler can still dispatch unrelated work
        level = ws.num("level")
        raise Stop("%s still fails the %s after %d round(s)%s" % (
            ws.ticket_name(), source, cap,
            " at level %d. the user decides what happens next" % level if level else ""))

    @classmethod
    def record(cls, ws, reply):
        text = read_reply(reply)
        if not engineering.marked(text):
            return super().record(ws, reply)
        engineering.record(ws, [text], "planner" if ws.get("repair_sha") else "builder")
        return "OK"

    @classmethod
    def hand_out(cls, ws):
        engineering.check_plan(ws)
        block_routes.at(ws, "before_build")
        ws.count_run()
        if KEY in ws.all:
            ws.st.root.pop(ws.st.key("block_wait_user"), None)
        ws.st["phase"] = "build"
        ws.st["attempt"] = ws.num("attempt") + 1
        story = ws.all.pop("comparison." + ws.get("num"), "")
        if story:
            ws.all["compared." + story] = "1"
            return ask_phase.Ask.hand_out(
                ws, "build", "architect",
                "Compare the conflicting API requirements in the ticket's review findings against the approved "
                "contract. Describe one combined regression covering both behaviors for the builder to add. "
                "Give read-only advice. If the contract must change, return ANSWER: USER.")
        storychecks.claim(ws)
        guards.mark_relay(ws, ws.st)
        testfirst.begin(ws)
        ws.save()
        from skywrights.conductor.handlers import ticket_agents

        ticket_agents.at_build(ws)
        return ws.emit("BUILD %s %s %s%s" % (ws.ticket(), ws.get("num"), ws.get("base"), ws.lane_word()))

    @classmethod
    def keep_note(cls, ws):
        """Commit the ticket file of a build that ended unresolved, its Attempt note and Status included, when it is
        the only change: the next builder starts from a clean tree and reads the note. Other changes stay for the
        clean-tree checks to name."""
        rel = proof.repo_relative(ws.ticket(), cwd=ws.folder)
        dirty = git.changes(cwd=ws.folder)
        if dirty == [rel] and git.commit_file(ws.ticket(), "chore(%s): %s attempt note" % (ws.feature, ws.get("num")),
                                              cwd=ws.folder):
            ws.log("ATTEMPT-NOTE")

    @classmethod
    def status_mismatch(cls, ws):
        """One supervised correction for the story status on a standalone task. Never infer success."""
        path = ws.at(ws.ticket())
        if not git.is_clean(cwd=ws.folder) or engineering.redirected(path):
            raise Stop("standalone ticket submitted with dirty or redirected inputs. Inspect the checkout")
        repeated = bool(ws.get("status_retry"))
        event = "STATUS-REPEATED" if repeated else "STATUS-MISMATCH"
        ws.log(event + " submitted expected resolved")
        message = ("Standalone ticket received Status: submitted. Expected Status: resolved. "
                   "Recheck the work and proof before correcting the status. All verification and review still apply.")
        tickets.set_open(path)
        tickets.append_section(path, "Attempt note", message)
        cls.keep_note(ws)
        if not git.is_clean(cwd=ws.folder):
            raise Stop("could not save standalone ticket status diagnostic")
        specialty.judged(ws, "unresolved", message)
        if repeated or ws.num("attempt") >= ws.max_retries or ws.lane or ws.get("repair_sha"):
            raise Stop("standalone ticket status correction exhausted or unavailable. " + message)
        ws.st["status_revision"] = git.head(cwd=ws.folder)
        if ws.get("delivery_id") and ws.driver() == "agent":
            ws.st["status_retry"] = "pending"
            return Outcome(ws.handoff())
        ws.st["status_retry"] = "active"
        ws.log("STATUS-RETRY")
        return Outcome(cls.hand_out(ws))

    @classmethod
    def after_red(cls, ws):
        """The red call ended with a commit: the engine checks and runs it, and only a red test lets the fix call start.
        A refused red is sent back as a test first failure."""
        report = testfirst.accept_red(ws)
        if report:
            ws.log("TESTFIRST-FAIL")
            ws.st["red_retry"] = "1"
            specialty.judged(ws, "rework", "Verification failed: test first")
            report = block_routes.on_fail(ws, "test first", report)
            return Outcome(ws.send_back("test first", report, kind="check"))
        testfirst.forget(ws)
        ws.st["attempt"] = ws.num("attempt") - 1  # the red call and the fix call are one attempt and one run
        ws.st["runs"] = ws.num("runs") - 1
        return Outcome(cls.hand_out(ws))

    @classmethod
    def judge(cls, ws):
        ws.check_code(ws.flow_edit_allowed())
        ask_phase.Ask.accept_user_reply(ws)
        if ws.get("status_retry") == "pending":
            if (git.head(cwd=ws.folder) != ws.get("status_revision") or not git.is_clean(cwd=ws.folder)
                    or tickets.status(ws.at(ws.ticket())) != "open"):
                raise Stop("ticket status handoff changed before resume")
            ws.st["status_retry"] = "active"
            ws.log("STATUS-RETRY")
            return Outcome(cls.hand_out(ws))
        if ws.get("red") == "1" and git.head(cwd=ws.folder) != ws.get("base"):
            return cls.after_red(ws)
        ws.log("CHECKS")  # the build ended: eval times the checks from here
        if ws.get("batch"):
            return Outcome(ws.scheduler().judge_batch())
        status = tickets.status(ws.at(ws.ticket()))
        name = ws.get("story_name")
        head = storychecks.validate(ws, status) if name else None
        finished = status == "submitted" if name else status in tickets.DONE
        if not name and status == "submitted":
            return cls.status_mismatch(ws)
        if ws.get("status_retry") == "active":
            ws.st["status_retry"] = "used"
            if not finished:
                raise Stop("ticket status correction did not finish. Inspect the open ticket")
            base = ws.get("status_revision")
            rel = proof.repo_relative(ws.ticket(), cwd=ws.folder)
            before = git.show_text(base + ":" + rel, cwd=ws.folder)
            expected = re.sub(r"(?m)^Status: open$", "Status: resolved", before, count=1)
            if (git.commit_sha("HEAD^", cwd=ws.folder) != base
                    or git.changed_paths(base, "HEAD", cwd=ws.folder) != [rel]
                    or git.show_text("HEAD:" + rel, cwd=ws.folder) != expected):
                raise Stop("ticket status correction must change only the standalone Status line in one commit")
        if not finished:
            if name:
                ws.log("TICKET-INTERRUPTED " + name)
                if not git.is_clean(cwd=ws.folder):
                    raise Stop("unfinished story ticket %s has uncommitted work. Preserve the edits and "
                               "commit the submission or an attempt note before resuming" % ws.ticket_name())
            if status in tickets.RESET:
                tickets.set_open(ws.at(ws.ticket()))
            cls.keep_note(ws)
            role, question = ask_phase.Ask.open_ask(ws)
            if role:
                specialty.judged(ws, "consultation_requested", "Builder requested advice from " + role)
                return Outcome(ask_phase.Ask.hand_out(ws, "build", role, question))
            specialty.judged(ws, "unresolved", "The ticket is still open after the build attempt.")
            if ws.num("attempt") >= ws.max_retries:
                raise Stop("%s is still unresolved after %d attempt(s)" % (ws.ticket_name(), ws.max_retries))
            return Outcome(cls.hand_out(ws))
        if not git.is_clean(cwd=ws.folder):
            raise Stop("working tree is dirty after %s, it should have been committed" % ws.ticket_name())
        if KEY in ws.all:
            ws.st.root.pop(ws.st.key("block_wait_user"), None)
        source, report, notes = storychecks.verify(ws, head) if name else buildchecks.walk(ws)
        if source:
            specialty.judged(ws, "rework", "Verification failed: " + source)
            report = block_routes.on_fail(ws, source, report)
            if source.startswith(depth.QUICK_CHECK):
                depth.retighten_ticket(ws.c, ws.ticket(), "quick check")
            return Outcome(ws.send_back(source, report, kind="check"))
        level = ws.measure_level()
        in_story = level >= 3 and stories.of(ws, ws.ticket()) is not None
        if in_story:  # it is reviewed with its story, whose end runs the full gate and the Done when checks
            storylevel.record(ws, level)
        if ws.checkpointing() and level >= 3 and not in_story:  # it keeps its own review, so the full gate and Done when run now too
            source, report, own = buildchecks.run(ws, [buildchecks.Gate(quick=False), buildchecks.DoneWhen(),
                                                       buildchecks.TicketAcceptance()])
            if source:
                specialty.judged(ws, "rework", "Verification failed: " + source)
                report = block_routes.on_fail(ws, source, report)
                return Outcome(ws.send_back(source, report, kind="check"))
            notes += own
        block_runtime.ticket(ws)
        rerouted = block_routes.at(ws, "after_build")
        if rerouted:
            return Outcome(rerouted)
        if name:
            storychecks.resolve(ws, head)
        specialty.judged(ws, "verified", "The ticket passed its configured build checks.")
        decision, review_pass, more, events = review.after_checks(
            level, ws.fast(), ws.gate_on, ws.checks_ran, ws.small_note() if level == 0 else "",
            proof.review_mode(ws.ticket_at_base()), ws.get("spec_ok"), ws.num("round"), ws.get("level_note"),
            pair=ws.reviewers == 2 and not ws.lane, checkpoint=ws.checkpointing(), story=in_story,
            managed=bool(ws.all.get("delivery_id")))
        if decision == "defer":
            return Outcome(ws.defer_review(), True)
        ws.st["review_pass"] = review_pass
        for event in events:
            if event == "REVIEW-SINGLE":
                ws.st["level_raised"] = ""
            ws.log(event)
        if review_pass in ("pair", "spec", "single"):  # every pass that judges the spec checklist
            more += cls.acceptance_note(ws)
        # Review.hand_out replaces review_sha with this revision. Keep the last reviewed
        # revision as a starting point for rechecking fixes, never as the scope boundary.
        previous = ws.get("review_sha")
        if ws.num("review_rounds") and re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", previous or ""):
            more.append('Start with changes since the last review (git diff --stat "%s..$END"). '
                        'Verify fixes and affected behavior, then complete the full ticket checklist '
                        'against the original base. Report all remaining findings together.' % previous)
        ws.st["review_notes"] = NOTE_SEP.join(notes + more)
        from skywrights.conductor.handlers import ticket_agents

        return Outcome(ticket_agents.hand_review(ws))

    @classmethod
    def acceptance_note(cls, ws):
        """For the review that judges the spec checklist (spec, single or pair): the tester's acceptance tests run
        after the ticket, so the reviewer sees which ones its work should have turned green. It ran only for a pair
        review before, so a spec reviewer never saw the failures of the tests its ticket delivers. [] when the plan
        has no acceptance tests yet, and for a ticket whose `Acceptance:` line the gate already ran."""
        end = ws.scheduler().end
        command = end.acceptance_command()
        if not command or end.tests_due() or (ws.gate_on and proof.acceptance_line(ws.ticket_at_base())):
            return []
        return buildchecks.acceptance_advice(ws, command)

    @classmethod
    def prompt(cls, ws):
        if ws.get("batch"):
            try:
                text = prompts.build("build", ws.scripts, ws.feature, ws.ticket(), ws.get("num"), ws.get("base"),
                                     top=ws.prompts_top, gate_on=bool(ws.gate_on), approved_builder_notes=(),
                                     python=prompts.python_word(ws.at(ws.commands)),
                                     context=step_context.of(ws.c, "build"))
                text += "\n" + ws.scheduler().batch_note() + "\n" + prompts.rules_note(ws.at(ws.commands), "build")
                text += ws.scout_findings()
                for path in [ws.ticket()] + ws.get("batch").split():
                    selected = specialty.select(ws, "builder", ticket=path, baseline=ws.plan_rev())
                    if selected:
                        num = tickets.number(path)
                        focus = prompts.specialty_parts(selected[0], ticket=num) + specialty.builder_notes(ws, selected)
                        text += "\n" + "\n\n".join(focus) + "\n"
                        specialty.stage(ws, "build", selected, ticket=num)
                return text
            except FileNotFoundError as err:
                raise Stop(str(err))
        story = stories.of(ws.c, ws.ticket()) if stories.active(ws.c) else None
        note = stories.handoff_text(ws.c, story.name) if story else ""
        if story:
            if ws.all.get("compared." + story.name):
                note += ("\nUse the architect comparison in the reviewed ticket. Add one combined regression "
                         "covering both API behaviors. Ask the user before any change of scope.")
            paths = stories.members(ws.c, story.name)
            note += ("\nThe conductor owns the claim for story %s. Story order for context only: %s. "
                     "Work only on %s, currently claimed. Commit Status: submitted and stop. "
                     "The conductor verifies and resolves it before assigning another ticket."
                     % (story.name, ", ".join(paths), ws.ticket()))
        note += testfirst.note(ws)
        return ticket_prompt(ws, "build", story=bool(story)) + ("\n" + note + "\n" if note else "")

    @classmethod
    def scout_questions(cls, ws):
        """A build's first attempt above level 1 (or with no level), never in a later round or after a question.
        Deep code scouts ask as for one level higher: a level 1 ticket gets one, a level 2 ticket the boundary too."""
        from skywrights.conductor.handlers import ticket_agents

        if not ticket_agents.scouts_on(ws, "build") or ws.num("round") or ws.num("asks") or ws.num("attempt") != 1:
            return []
        level = ws.num("level")
        if ws.settings.scout_code == "deep" and level in (1, 2):
            level += 1
        return scouts.build(proof.repo_relative(ws.ticket(), cwd=ws.folder), ws.get("base"), lanes.touches(ws.ticket_at_base()) or [],
                            level)
