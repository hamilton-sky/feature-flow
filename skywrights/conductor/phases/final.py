"""The feature review: every ticket is resolved but some skipped their own review, so the whole feature is
reviewed once. It is no ticket's phase and has no lane; a failure becomes a fix ticket."""

from pathlib import Path

from skywrights.infra import redaction
from skywrights.conductor import completion, fix_floor, paired, prompts, review_history, scouts, step_context, stories
from skywrights.plan import tickets
from skywrights.infra import git, state
from skywrights.conductor import guards
from skywrights.conductor.gatenote import gate_note
from skywrights.conductor.errors import Stop
from skywrights.conductor.store import NOTE_SEP
from skywrights.conductor.phases import specialty
from skywrights.conductor.phases.base import Outcome, Phase
from skywrights.conductor.phases.review import record_verdict, take_verdict
from skywrights.conductor.replies import SECOND


class Final(Phase):
    name = "final"
    lane_scoped = False
    who = "feature review"

    @classmethod
    def round_tickets(cls, ws):
        """[(NN, base)] of the tickets a story or checkpoint review passed in a "story" run, which the review of the
        whole delivery at the end covers again, else []."""
        if stories.review(ws):
            return []
        return [tuple(item.split(":", 1)) for item in ws.all.get("reviewed", "").split() if ":" in item]

    @classmethod
    def feature_base(cls, ws):
        """The oldest base of the deferred tickets and the round's reviewed ones: the review covers from there to
        HEAD."""
        if story := stories.review(ws):
            return ws.all.get("story_review_base." + story[0]) or stories.oldest_base(stories.review_items(ws))
        bases = sorted({base for _, base in ws.deferred() + cls.round_tickets(ws)})
        if len(bases) == 1:
            return bases[0]
        result = git._git("merge-base", "--octopus", *bases, check=False)
        if result.returncode != 0 or not result.stdout.strip():
            raise Stop("cannot find where the deferred tickets started: %s" % result.stderr.strip())
        return result.stdout.strip()

    @classmethod
    def ticket_rev(cls, ws):
        """The commit the feature reviewer reads the tickets' text at: the run's approved plan, pinned at the start and
        moved by each accepted re-plan or plan repair, so a repaired ticket reads as the repair left it. The review's
        base when the run pinned none."""
        base = ws.all["final_base"]
        rev = specialty.approved_revision(ws, base)
        return rev if rev != base and git.is_ancestor(rev, "HEAD") else base

    @classmethod
    def hand_out(cls, ws, retry=False):
        """Every ticket is resolved but some skipped their own review: review the whole feature once."""
        ws.count_run()
        ws.all.update({"phase": "final", "num": "all", "ticket": ""})  # the log names the feature review `all`
        whole_delivery = (not stories.review(ws) and not cls.tickets_left(ws)
                          and completion.delivery_review_required(ws.c))
        ws.all["final_base"] = ws.all["completion_base"] if whole_delivery else cls.feature_base(ws)
        if whole_delivery:
            ws.all["delivery_review"] = "1"
        else:
            ws.all.pop("delivery_review", None)
        if ws.checkpointing():
            ws.all["checkpoint_mid"] = "1" if cls.tickets_left(ws) else ""
        ws.snapshot_code()  # what check_code holds the feature review to; with lanes, no ticket's snapshot is here
        ws.all["review_attempt"] = (ws.num("review_attempt") if retry else 0) + 1  # not the last ticket's count
        ws.all["review_sha"] = git.head()
        ws.all["verdict"] = ""
        if stories.pair(ws):
            paired.assign(ws)
        guards.mark_relay(ws, ws.all)
        ws.save()
        return ws.emit("REVIEW %s all %s%s" % (ws.plan.as_posix(), ws.all["final_base"],
                                               " pair" if stories.pair(ws) else ""))

    @classmethod
    def judge(cls, ws):
        ws.check_code(final=True)
        note = ws.undo_edit(ws.all.get("review_sha", ""), "reviewer", "a reviewer")
        if note and ws.get("verdict") != "fail":
            ws.edit_retry(note, ws.num("review_attempt"), "the feature reviewer of %s kept changing files" % ws.feature)
            return Outcome(cls.hand_out(ws, retry=True))
        ws.all["edit_note"] = ""
        verdict = take_verdict(ws, ws.feature)
        story = stories.review(ws)
        if verdict == "pass" and story:
            ws.all.pop("story_scout_scope", None)
            ws.write_due("story review (left for later)")
            stories.passed(ws)
            return Outcome(ws.scheduler().resume())
        if verdict == "fail" and story:
            if ws.get("scout_key") == ws.phase_key() and scouts.section(
                    ws.state_file.parent, ws.feature, ws.scout_slot(), ws.num("scout_n")):
                ws.all["story_scout_scope"] = cls.story_scout_scope(ws, story[0])
            stories.failed(ws, state.read_text(ws.findings_file, "findings") or "")
            return Outcome(ws.scheduler().resume())
        if verdict == "pass":
            reviewed = ws.all.get("review_sha")
            if ws.num("final_round"):
                review_sha = ws.all.get("review_sha")
                if not review_sha or review_sha != git.head():
                    raise Stop("feature repair review does not cover the current revision")
                fix_floor.record_verified(ws, "feature-review", review_sha)
            ws.write_due("feature review (left for later)")
            mid = ws.all.get("checkpoint_mid") and ws.deferred() + cls.round_tickets(ws)
            if ws.all.pop("delivery_review", ""):
                # Follow-up writes may commit plan metadata after the review.
                head = git.head()
                if not reviewed or not git.is_ancestor(reviewed, head) or git.changed_paths(
                        reviewed, head, exclude=ws.plan.as_posix()):
                    raise Stop("the application changed after whole-delivery review")
                ws.all["delivery_review_head"] = head
                ws.all.pop("review_repairs", None)
            for key in ("phase", "deferred", "reviewed", "final_base", "final_round", "review_attempt", "review_sha",
                        "scout_key"):
                ws.all[key] = ""
            for key in ("checkpoint_sha", "checkpoint_round", "checkpoint_wait", "checkpoint_mid", "checkpoint_acceptance"):
                if key in ws.all:
                    ws.all[key] = ""
            if mid:
                stories.keep_for_end(ws, mid)
            ws.save()
            ws.log("FEATURE-PASS")
            return Outcome(ws.scheduler().resume())
        if verdict == "fail":
            round_no = ws.num("final_round") + 1
            if round_no > ws.max_rounds:
                raise Stop("the feature review of %s still fails after %d round(s). the user decides what happens next"
                           % (ws.feature, ws.max_rounds))
            from skywrights.conductor import interpreter  # the handlers import the phases

            findings = state.read_text(ws.findings_file, "findings") or ""
            if ws.all.get("delivery_id") and ws.all.get("delivery_review"):
                # End the assignment, retaining its findings until a human approves a repair.
                key = review_history.save(ws, findings, final=True)
                if not key or not findings.strip():
                    raise Stop("restore the failed review evidence before continuing")
                keys = ws.all.get("review_repairs", "").split()
                ws.all.update(phase="", pending_fix=key, review_repairs=" ".join([*keys, key]))
                ws.save()
                ws.log("REVIEW-REPAIR-REQUIRED")
            fix_floor.require_authorized(ws, "feature review")
            fixed = interpreter.walk(ws, "run", {"stage": "review-fail", "round": round_no, "findings": findings})
            path = Path(fixed.line) if fixed is not None else cls.fix_ticket(ws, round_no, findings)
            if not git.commit_file(path, "chore(%s): fixes from the feature review, round %d" % (ws.feature, round_no)):
                raise Stop("cannot commit %s. this session must be allowed to run git commit" % path.as_posix())
            ws.all.update({"phase": "", "final_round": round_no, "review_attempt": 0, "review_sha": ""})
            if ws.checkpointing():  # the next checkpoint waits for this fix ticket
                ws.all["checkpoint_wait"] = tickets.number(str(path))
            ws.save()
            ws.log("FEATURE-FAIL")
            return Outcome(ws.scheduler().resume())
        if ws.num("review_attempt") >= ws.max_retries:
            raise Stop("no verdict from the feature review of %s after %d attempt(s)" % (ws.feature, ws.max_retries))
        return Outcome(cls.hand_out(ws, retry=True))

    @classmethod
    def fix_ticket(cls, ws, round_no, findings):
        """Write the feature review's findings as a new open ticket, numbered after the last one."""
        folder = tickets.ticket_folder(ws.plan)
        nums = [int(tickets.number(p)) for p in tickets.ticket_files(str(folder)) if tickets.number(p).isdigit()]
        num = "%02d" % (max(nums or [0]) + 1)
        path = folder / ("%s-feature-review-fixes-%d.md" % (num, round_no))
        quoted = "\n".join("> " + line if line else ">" for line in redaction.diagnostic(findings).strip("\n").splitlines()) or "> (none)"
        floor, allows = fix_floor.lines(folder)
        path.write_text(
            "# Fix the findings of the feature review, round %d\n\n"
            "Type: task\nStatus: open\nBlocked by: —\nTest first: no\nLevel: 2\n%s"
            "Check: none the findings require independent feature review of the repaired revision\n\n"
            "The review of the whole feature (from commit %s) failed. Fix each finding below that is a blocker or a "
            "major, in the files it names. A minor is optional.\n\n%s"
            "## Not in this ticket\n\n- Anything the findings do not name.\n\n"
            "## Done when\n\n- The independent reviewer confirms each blocker and major finding is fixed or does not apply.\n"
            "- The configured Test gate passes.\n\n"
            "## Verification\n\n"
            "The independent feature reviewer checks the findings against the repaired revision. The conductor records "
            "the reviewed revision against this repair "
            "ticket only after that review passes.\n\n"
            "## Findings\n\n%s\n\n## Answer\n" % (round_no, floor, ws.all.get("final_base", ""), allows, quoted),
            encoding="utf-8")
        return path

    @classmethod
    def prompt(cls, ws):
        nums = list(dict.fromkeys(num for num, _ in stories.review_items(ws) + cls.round_tickets(ws)))
        if ws.all.get("delivery_review"):
            nums = sorted(key.split(".", 1)[1] for key in ws.all if key.startswith("ticket_pass."))
        tasks = tickets.ticket_folder(".").as_posix()
        selected = specialty.select(ws, "reviewer", baseline=ws.all["final_base"])
        deferred = specialty.deferred_reviewers(ws, ws.plan / tasks, nums)
        word = "review-checkpoint" if ws.checkpointing() else "review-feature"

        def one(part):
            text = prompts.feature_review(
                ws.scripts, ws.feature, ws.plan.as_posix(), ws.all["final_base"], nums,
                [n for n in [cls.checkpoint_note(ws), cls.final_note(ws), gate_note(ws, ws.all.get("review_sha")),
                             ws.all.get("edit_note", "")] + stories.notes(ws, part) if n],
                tasks, ws.prompts_top, specialty=selected[0] if selected else None,
                deferred=[(num, pick[0] if pick else None) for num, pick in deferred],
                python=prompts.python_word(ws.at(ws.commands)), context=step_context.of(ws.c, "feature-review"),
                ticket_rev=cls.ticket_rev(ws), story=stories.review(ws))
            return text + guidance
        try:
            guidance = prompts.rules_note(ws.at(ws.commands), word) + ws.scout_findings()
            text = one(0) + ("\n%s\n\n%s" % (SECOND, one(1)) if stories.pair(ws) else "")
        except FileNotFoundError as err:
            raise Stop(str(err))
        specialty.stage(ws, word, selected)
        for num, pick in deferred:
            specialty.stage(ws, word, pick, ticket=num)
        return text

    @classmethod
    def tickets_left(cls, ws):
        """True when some ticket of the plan is not resolved yet: the review is a checkpoint, not the last one."""
        folder = tickets.ticket_folder(ws.plan)
        return any(tickets.status(p) not in tickets.DONE + ("parked", "wontfix")
                   for p in tickets.ticket_files(str(folder)))

    @classmethod
    def checkpoint_note(cls, ws):
        """What the reviewer of a checkpoint is told: the conductor's checks it can count on, and its scope."""
        if not ws.checkpointing() or ws.all.get("checkpoint_sha") != ws.all.get("review_sha"):
            return ""
        note = ("the conductor ran the full gate and each of these tickets' Done when checks at HEAD, and they "
                "passed; each ticket also passed the floor guard and the footprint check as it was built. read the "
                "combined diff for what those checks cannot see")
        if ws.all.get("checkpoint_mid"):
            note += (". this is a checkpoint, not the end: tickets not built yet are not part of this review, so do "
                     "not report what they will add")
        if ws.all.get("checkpoint_acceptance"):
            note += "\n" + ws.all["checkpoint_acceptance"].replace(NOTE_SEP, "\n")
        return note

    @classmethod
    def final_note(cls, ws):
        if stories.review(ws):
            return ""
        round_no = ws.num("final_round")
        reviewed = [num for num, _ in cls.round_tickets(ws)]
        note = ("tickets %s were reviewed with their story or checkpoint as they were built. this review is of the whole delivery: look for what "
                "a review of one ticket cannot see, such as how the tickets fit together, a caller one ticket changed "
                "and another relies on, and a check one ticket weakened" % ", ".join(reviewed)) if reviewed else ""
        if ws.all.get("delivery_review") and ws.all.get("review_repairs"):
            try:
                reports = [review_history.read(ws.state_file.parent, ws.feature, key)
                           for key in ws.all["review_repairs"].split()]
            except (ValueError, OSError) as err:
                raise Stop("restore the unresolved review evidence") from err
            return note + "\nVerify each finding against the repair. Previous review data follows.\n" + "\n".join(reports)
        if not round_no:
            return note
        return (note + ". " if note else "") + (
            "this is round %d of the feature review: the last round's findings are in the newest feature-review-fixes "
            "ticket. check that each blocker and major is fixed" % (round_no + 1))

    @classmethod
    def record(cls, ws, reply):
        return record_verdict(ws, reply, final=True)

    @classmethod
    def story_scout_scope(cls, ws, story):
        return scouts.review_scope(story, ws.get("final_base"), ws.get("review_sha"),
                                   tickets.ticket_folder(ws.plan).as_posix(), ws.folder)

    @classmethod
    def scout_questions(cls, ws):
        """The first round of the feature review."""
        if not ws.scouts_on or ws.num("review_attempt") != 1 or ws.num("final_round"):
            return []
        story = stories.review(ws)
        previous = ws.all.get("story_scout_scope")
        if story and previous and previous == cls.story_scout_scope(ws, story[0]):
            return []
        tasks = tickets.ticket_folder(ws.plan).as_posix()
        return scouts.review(ws.get("final_base"), tasks)

    @classmethod
    def key(cls, ws):
        return "final:%s:%s:%s" % (ws.get("final_base"), ws.num("final_round"), ws.num("review_attempt"))
