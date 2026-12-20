"""The end of a run, shared by every scheduler: acceptance tests due (the tester), the acceptance run, the
feature review for deferred tickets, and the DONE line."""


from feature_flow.conductor import lanes
from feature_flow.verify import acceptance, checks, proof
from feature_flow.plan import tickets
from feature_flow.infra import git
from feature_flow.conductor import block_runtime, checkpoint, completion, depth, fix_floor, guards, health, interpreter
from feature_flow.conductor.handlers import run_steps
from feature_flow.conductor.errors import Stop
from feature_flow.conductor.phases.final import Final
from feature_flow.conductor.phases.test import Test, _attempt_log


class EndOfRun:
    def __init__(self, c, scheduler, lanes=False):
        self.c = c
        self.scheduler = scheduler  # resumes the run after a failed acceptance run became a fix ticket
        self.lanes = lanes  # a lane run removes its worktrees at DONE and clears only the run's owner

    # ---- the tester: acceptance tests written from spec.md before the build, run once every ticket is done --

    def acceptance_command(self):
        """commands.md's Acceptance command as committed, or "" when the plan has none: then there is no tester."""
        c = self.c
        return tickets.commands_text_value(c.show_head(c.commands), "Acceptance")

    def acceptance_folder(self):
        """Where the tester's tests live, relative to the repo, with a trailing slash. Inside the plan folder, so
        the floor guard already keeps every builder out of it."""
        return proof.repo_relative(self.c.plan / "acceptance").rstrip("/") + "/"

    def tests_due(self):
        """True when the plan has an Acceptance command and no acceptance tests are committed yet."""
        if not self.acceptance_command():
            return False
        listed = git._git("ls-tree", "-r", "--name-only", "HEAD", "--", self.acceptance_folder(), check=False)
        return listed.returncode == 0 and not listed.stdout.strip()

    def tester(self):
        """The tester's line when acceptance tests are due, else None."""
        return Test.hand_out(self.c) if self.tests_due() else None

    def before(self, base_due, busy=()):
        """The run steps before a ticket is picked (the base gate, the tester): a Result when one hands out a line."""
        if base_due and run_steps.lacks_gate(self.c, "each"):
            guards.before_ticket(self.c, busy, only=("base",))
        return interpreter.walk(self.c, "run", {"stage": "before", "end": self, "base_due": base_due, "busy": busy})

    def run_acceptance(self):
        """Run the Acceptance command from the top of the repo. It must leave the working tree as it was."""
        c = self.c
        c.all["num"] = "accept"
        head = git.head()
        result = checks.smoke(self.acceptance_command(), c.gate_timeout)
        if git.head() != head:
            raise Stop("Acceptance changed the verified revision. Inspect the checkout before retrying.")
        dirty = git.changes()
        if dirty:
            raise Stop("the Acceptance command of %s changed the working tree: %s. it must not change it"
                       % (c.feature, " ".join(dirty[:5])))
        return result

    def check_acceptance(self):
        """Recheck at each completion boundary. HEAD cannot identify runtime or service inputs."""
        c = self.c
        if not self.acceptance_command():
            return None
        if c.all.get("accept_rulings"):
            return Test.hand_out(c)
        head = git.head()
        c.all.pop("accept_sha", None)
        result = self.run_acceptance()
        if git.head() != head:
            raise Stop("Acceptance changed the verified revision. Inspect the checkout before retrying.")
        commands = c.show_head(c.commands)
        problem = (acceptance.report_problem(result, commands, before=False) if result.ok else
                   acceptance.initial_problem(result, commands, repair=True))
        if problem:
            c.log("ACCEPT-INCONCLUSIVE")
            c.save()
            log = _attempt_log(result.out)
            raise Stop("Acceptance inconclusive: %s%s" % (problem, ". Private diagnostics: " + log if log else ""))
        if result.ok:
            c.log("ACCEPT-PASS " + self.acceptance_command())
            if c.num_all("accept_round"):
                fix_floor.record_verified(c, "acceptance", head)
            c.all["accept_sha"] = head
            c.save()
            return None
        c.log("ACCEPT-FAIL " + self.acceptance_command())
        log = _attempt_log(result.out)
        fix_floor.require_authorized(c, "acceptance", log)

        depth.retighten_all(c, "acceptance")
        out = interpreter.walk(c, "run", {"stage": "accept-fail", "end": self})
        return out.line if out is not None else self.fix_acceptance()

    def fix_acceptance(self):
        """The acceptance run failed: write it as a fix ticket, commit it and go on with it."""
        c = self.c
        round_no = c.num_all("accept_round") + 1
        if round_no > c.max_rounds:
            raise Stop("the acceptance tests of %s still fail after %d round(s) of fixes. the user decides what happens "
                       "next: the last fix ticket says what failed" % (c.feature, c.max_rounds))
        path = self.acceptance_ticket(round_no)
        if not git.commit_file(path, "chore(%s): acceptance test fixes, round %d" % (c.feature, round_no)):
            raise Stop("cannot commit %s. this session must be allowed to run git commit" % path.as_posix())
        c.all.update({"accept_round": round_no, "accept_num": tickets.number(str(path)), "phase": ""})
        c.save()
        return self.scheduler.resume()

    def acceptance_ticket(self, round_no):
        """Write the failing acceptance run as a new open ticket, numbered after the last one."""
        c = self.c
        folder = tickets.ticket_folder(c.plan)
        nums = [int(tickets.number(p)) for p in tickets.ticket_files(str(folder)) if tickets.number(p).isdigit()]
        path = folder / ("%02d-acceptance-fixes-%d.md" % (max(nums or [0]) + 1, round_no))
        quoted = "    The approved acceptance assertions failed. Rerun the acceptance command locally."
        tests = self.acceptance_folder()
        floor, allows = fix_floor.lines(folder)
        path.write_text(
            "# Make the acceptance tests pass, round %d\n\n"
            "Type: task\nStatus: open\nBlocked by: —\nTest first: no\nLevel: 2\n%s"
            "Check: none acceptance runs at feature completion so the product owner dispute can be resolved first\n\n"
            "Every ticket is resolved, but the acceptance tests fail. The tester wrote them in `%s` from spec.md "
            "before the build, so they check what the product owner asked for, not how it was built. Fix the code "
            "so they pass. You may run the Acceptance command from `commands.md`.\n\n%s"
            "If you are sure a test asks for something spec.md does not say, do not work around it, and do not "
            "change the test: the floor guard fails any change under `%s`. Add a `## Ask: po` section to this ticket "
            "that names the test, what it expects and the spec.md line it disagrees with, and stop. The product owner "
            "rules on it. A test it rules wrong is left failing here and goes back to the tester once this ticket is "
            "resolved.\n\n"
            "## Not in this ticket\n\n- Any file under `%s`.\n\n"
            "## Done when\n\n- The acceptance assertions pass, apart from tests the product owner ruled wrong in this ticket.\n"
            "- The configured Test gate passes.\n\n"
            "## Verification\n\n"
            "The conductor reruns the Acceptance command from `commands.md` at feature completion. If the product "
            "owner rules a test wrong, the tester updates it before that run. The conductor records the passing "
            "revision against this repair ticket.\n\n"
            "## The failing run\n\n%s\n\n## Answer\n"
            % (round_no, floor, tests, allows, tests, tests, quoted),
            encoding="utf-8")
        return path

    # ---- no ticket left -------------------------------------------------

    def checkpoint_before_end(self):
        """A repaired feature enters the end flow so acceptance runs before the next feature review."""
        c = self.c
        return checkpoint.due(c) and not (c.num_all("final_round") and not Final.tickets_left(c))

    def finish(self, managed):
        """Every ticket is resolved (and, with lanes, merged): the run steps after the tickets (the last checkpoint of
        a checkpointed gate, the acceptance run, the feature review for the deferred tickets), then DONE. Serial runs
        check tests due before they ask for the next ticket, lane runs only when no lane is busy, so the tester is not
        part of this step."""
        c = self.c
        if run_steps.lacks_gate(c, "end") and checkpoint.due(c, at_end=True) and checkpoint.run(c) == checkpoint.REOPENED:
            return self.scheduler.resume()
        ctx = {"stage": "end", "end": self}
        out = interpreter.walk(c, "run", ctx)
        if out is not None:
            return out.line
        if not ctx.get("finished"):  # a flow without a feature review
            block_runtime.finish(c)
        if c.deferred() or Final.round_tickets(c):
            return Final.hand_out(c)
        health.end(c)  # the second audit and the check of the changed files; may stop a careful run
        completion.verify(c, managed)
        if completion.delivery_review_required(c) and c.all.get("delivery_review_head") != git.head():
            return Final.hand_out(c)
        if self.lanes:
            try:
                lanes.remove_all(c.top, c.feature)
            except RuntimeError as err:
                raise Stop("lane cleanup stopped: %s. Run next again after saving the files" % err)
        done = c.num("done")
        followups = c.num("followups")
        if self.lanes:
            c.all["owner"] = ""
        else:
            c.st["phase"] = ""
            c.st["owner"] = ""
        block_runtime.done(c)
        if c.gate_on and c.all.get("delivery_id"):
            c.all["completion_head"] = git.head()
        c.save()
        return c.emit("DONE %s is complete: %d ticket(s) resolved in this run%s" % (
            c.feature, done, "; %d passed with follow-ups in %s" % (followups, (c.plan / "followups.md").as_posix())
            if followups else ""))
