"""The edge cases table of spec.md: admission at `start`, boundary behaviour, proposals and the `blocks` commands."""

import copy
import json
import re
import unittest

import dynflow_support as s

T1, T2 = "plans/f/tasks/01-a.md", "plans/f/tasks/02-b.md"
ONE = (("01-a", "A", "—", ()),)
FIRST_FAIL = "SPEC\n\n1. blocker work-01-a.txt: wrong - write it again\n\nREVIEW: FAIL\n"


def start_refused(test, flow, mode="careful", tickets=ONE, **kwargs):
    run = s.Run(test, tickets=tickets, flow=flow, mode=mode, **kwargs)
    code, out = run.call("start")
    return code, out


def sh_step():
    return {"id": "shell-step", "type": "command", "version": 1, "at": "after_build",
            "inputs": {"shell": "echo hi", "timeout_seconds": 1}, "reason": "A shell line."}


@s.requires_blocks
class Admission(unittest.TestCase):
    # A version 2 flow that changes a template step: `start` stops with `Block Flow must keep the built-in <mode>
    # template intact`, as today.
    def test_a_changed_template_step_stops_start(self):
        flow = s.mode_flow("careful")
        s.step_of(flow, "build")["reason"] += " Changed."
        code, out = start_refused(self, flow)
        self.assertEqual(code, 1, out)
        self.assertIn("Block Flow must keep the built-in careful template intact", out)

    # A version 2 flow marked `unsafe`: it may validate, but `start` stops: `Block Flow marked unsafe cannot run`.
    def test_an_unsafe_flow_cannot_run(self):
        flow = s.mode_flow("careful", unsafe="The done-when check is covered elsewhere.")
        flow["steps"] = [step for step in flow["steps"] if step["id"] != "done-when"]
        s.step_of(flow, "tickets")["inputs"]["steps"].remove("done-when")
        s.step_of(flow, "ticket-acceptance")["needs"] = ["footprint"]
        code, out = start_refused(self, flow)
        self.assertEqual(code, 1, out)
        self.assertIn("Block Flow marked unsafe cannot run", out)

    # An appended `command` ... step, or an `agent` that may write: `start` stops with `unsupported Block Flow step
    # <id>`.
    def test_unsupported_appended_steps_stop_start(self):
        writer = {"id": "writer", "type": "agent", "version": 1, "at": "after_build",
                  "inputs": {"role": "ticket-builder", "access": "workspace"}, "reason": "A second builder."}
        for step in (sh_step(), writer):
            with self.subTest(step=step["id"]):
                code, out = start_refused(self, s.flow_with([step]))
                self.assertEqual(code, 1, out)
                self.assertIn("unsupported Block Flow step %s" % step["id"], out)

    # An `after_review` step in a `small` flow: `start` stops: small defers ticket reviews to the feature review, so
    # the boundary is never reached.
    def test_an_after_review_step_in_a_small_flow_stops_start(self):
        flow = s.flow_with([s.AUTH_TOUCH, s.SECURITY_REVIEW], mode="small")
        code, out = start_refused(self, flow, mode="small")
        self.assertEqual(code, 1, out)
        self.assertTrue(out.startswith("STOP"), out)
        self.assertIn("small", out)

    # A `decide`, `ask_human` or `review` at `after_tickets`: refused by admission.
    def test_decisions_and_reviews_after_tickets_are_refused(self):
        late_review = {"id": "late-review", "type": "review", "version": 2, "at": "after_tickets",
                       "inputs": {"reviewers": 1, "rounds": 2, "on_fail": "stop", "scope": "ticket"},
                       "reason": "A review once the tickets are done."}
        control = s.Run(self, tickets=ONE, flow=s.flow_with([s.confirm_step("before_build")]))
        self.assertEqual(control.call("start")[0], 0)  # the same flow with the step at a boundary that takes it
        for step in (s.confirm_step("after_tickets"), late_review):
            with self.subTest(step=step["id"]):
                code, out = start_refused(self, s.flow_with([step]))
                self.assertEqual(code, 1, out)
                self.assertTrue(out.startswith("STOP"), out)

    # A review `specialty` that is not registered: `start` stops naming the specialty.
    def test_an_unregistered_specialty_stops_start(self):
        review = copy.deepcopy(s.SECURITY_REVIEW)
        review["inputs"]["specialty"] = "no-such-specialty"
        code, out = start_refused(self, s.flow_with([s.AUTH_TOUCH, review]))
        self.assertEqual(code, 1, out)
        self.assertIn("no-such-specialty", out)

    # A `when` fact the conductor cannot measure at that boundary (a ticket fact at `after_tickets`): refused by the
    # validator.
    def test_a_fact_the_boundary_does_not_have_is_refused_by_the_validator(self):
        late = {"id": "late", "type": "when", "version": 2, "at": "after_tickets",
                "inputs": {"condition": {"touches": "src/"}, "then": ["stop"]}, "reason": "A ticket fact too late."}
        code, result = s.validate(s.flow_with([late]))
        self.assertEqual(code, 1, result)
        self.assertFalse(result["valid"])
        self.assertTrue(any("touches" in issue["message"] or "touches" in issue["path"]
                            for issue in result["issues"]), result)
        in_time = dict(late, at="after_review")  # the same fact where it can be measured
        code, result = s.validate(s.flow_with([in_time]))
        self.assertEqual((code, result["valid"]), (0, True), result)


@s.requires_blocks
class Boundaries(unittest.TestCase):
    # Two boundary steps at one boundary: they run in flow order; a route to `stop` or `build` ends the boundary.
    # A route to `stop`: `STOP <ticket> stopped by Block Flow step <step>: <reason>`, exit 1, and every later `next`
    # prints it.
    def test_a_route_to_stop_ends_the_boundary_and_every_next_repeats_it(self):
        first = {"id": "halt-src", "type": "when", "version": 2, "at": "after_review",
                 "inputs": {"condition": {"touches": "src/"}, "then": ["stop"]}, "reason": "Nobody touches src/."}
        second = {"id": "never-run", "type": "when", "version": 2, "at": "after_review",
                  "inputs": {"condition": {"touches": "src/"}, "then": ["security-review"]},
                  "reason": "Would add a review."}
        run = s.Run(self, tickets=ONE, flow=s.flow_with([first, second, s.SECURITY_REVIEW]))
        run.start()
        run.next(0)
        run.build(T1, {"src/a.py": "x = 1\n"})
        for _ in range(2):
            run.next(0)
            run.verdict(s.PASS)
        for _ in range(2):
            code, out = run.next()
            self.assertEqual(code, 1, out)
            self.assertRegex(out, r"^STOP \S*01\S* stopped by Block Flow step halt-src: \S")
        self.assertTrue(run.has_event("BLOCK-ROUTE halt-src then script"), run.log())
        self.assertFalse([t for _, t in run.log_events() if t.startswith("BLOCK-ROUTE never-run")], run.log())

    # A run_check reached by a route fails: the ticket is sent back with the check's output.
    def test_a_failing_check_reached_by_a_route_sends_the_ticket_back(self):
        failing = "Block check broken: `%s -c \"import sys; print('boom output'); sys.exit(1)\"`\n" % s.PY
        route = {"id": "src-check", "type": "when", "version": 2, "at": "after_build",
                 "inputs": {"condition": {"touches": "src/"}, "then": ["broken-check"]}, "reason": "Check src/."}
        check = {"id": "broken-check", "type": "run_check", "version": 1, "inputs": {"check_id": "broken"},
                 "reason": "A check that fails."}
        run = s.Run(self, tickets=ONE, flow=s.flow_with([route, check]), commands_extra=failing)
        run.start()
        run.next(0)
        run.build(T1, {"src/a.py": "x = 1\n"})
        code, out = run.next(0)
        self.assertTrue(out.startswith("BUILD %s " % T1), out)
        feedback = run.prompt()[1] + (run.dir / T1).read_text(encoding="utf-8")
        self.assertIn("boom output", feedback)

    # `decide <step> ...` when no such decision is pending: `STOP no Block Flow decision <step> is pending`, exit 1,
    # nothing recorded.
    def test_deciding_a_step_that_is_not_pending_is_refused(self):
        run = s.Run(self, tickets=ONE, flow=s.flow_with(s.EXAMPLE_STEPS))
        run.start()
        code, out = run.decide("next-move", "DECIDE: rebuild again\n")
        self.assertEqual((code, out), (1, "STOP no Block Flow decision next-move is pending"))
        self.assertFalse([t for _, t in run.log_events() if t.startswith("BLOCK-ROUTE")], run.log())


@s.requires_blocks
class Proposals(unittest.TestCase):
    def run_with(self, auto=False, flow=None, tickets=ONE):
        run = s.Run(self, tickets=tickets, checks=("migration",), flow=flow or s.flow_with([]))
        run.start(auto=auto)
        return run

    def stricter(self, run):
        new = copy.deepcopy(run.read_flow())
        s.append_step(new, s.check_step("migration"))
        return {"reason": "A migration check.", "flow": new}

    # A second proposal while one waits: `STOP a Block Flow change <digest12> is already waiting`.
    def test_a_second_proposal_while_one_waits_is_refused(self):
        run = self.run_with()
        waiting = {"reason": "One more ticket.", "flow": run.read_flow(), "tickets": {"02-b.md": s.Run.ticket("B", "01")}}
        code, out = run.propose(waiting)
        self.assertEqual(code, 0, out)
        digest = s.digest_of(out)[1]
        code, out = run.propose(self.stricter(run))
        self.assertEqual(code, 1, out)
        self.assertIn("STOP a Block Flow change %s is already waiting" % digest[:12], out)

    # A proposal that fails validation (floor included): `REFUSED forbidden <digest>: invalid Block Flow at <path>:
    # <message>`.
    def test_an_invalid_proposal_is_refused_as_forbidden(self):
        run = self.run_with()
        bad = copy.deepcopy(run.read_flow())
        bad["steps"] = [step for step in bad["steps"] if step["id"] != "floor-guard"]
        s.step_of(bad, "tickets")["inputs"]["steps"].remove("floor-guard")
        s.step_of(bad, "footprint")["needs"] = ["ticket-gate"]
        code, out = run.propose({"reason": "Drop the floor guard.", "flow": bad})
        self.assertEqual(code, 1, out)
        self.assertRegex(out, r"(?m)^REFUSED forbidden [0-9a-f]{64}: invalid Block Flow at \S+: \S")

    # A stricter proposal without `adopt: stricter`: waits for the user's yes; under auto or agent it is refused
    # (nobody can say yes).
    def test_a_stricter_proposal_without_adopt_waits_or_is_refused_under_auto(self):
        run = self.run_with()
        head = run.repo.head()
        code, out = run.propose(self.stricter(run))
        self.assertEqual(code, 0, out)
        kind, digest = s.digest_of(out)
        self.assertEqual(kind, "stricter")
        self.assertRegex(out, r"(?m)^APPROVAL %s$" % digest)
        self.assertEqual(run.repo.head(), head)
        for env in ({"auto": True},):
            auto = self.run_with(**env)
            code, out = auto.propose(self.stricter(auto))
            self.assertEqual(code, 1, out)
            self.assertRegex(out, r"(?m)^REFUSED stricter [0-9a-f]{64}: ")

    # A proposal that adds `adopt: stricter` or removes an appended step: looser: the user's yes, refused under auto
    # or agent.
    def test_adding_adopt_is_looser(self):
        run = self.run_with()
        new = copy.deepcopy(run.read_flow())
        new["adopt"] = "stricter"
        code, out = run.propose({"reason": "Allow adoption.", "flow": new})
        self.assertEqual(code, 0, out)
        self.assertEqual(s.digest_of(out)[0], "looser")
        self.assertRegex(out, r"(?m)^APPROVAL [0-9a-f]{64}$")
        auto = self.run_with(auto=True)
        new = copy.deepcopy(auto.read_flow())
        new["adopt"] = "stricter"
        code, out = auto.propose({"reason": "Allow adoption.", "flow": new})
        self.assertEqual(code, 1, out)
        self.assertRegex(out, r"(?m)^REFUSED looser [0-9a-f]{64}: ")

    # An approval with a digest that does not match the waiting draft: `STOP`, nothing committed, the draft still
    # waits.
    def test_an_approval_with_the_wrong_digest_commits_nothing(self):
        run = self.run_with()
        head = run.repo.head()
        code, out = run.propose({"reason": "One more ticket.", "flow": run.read_flow(),
                                 "tickets": {"02-b.md": s.Run.ticket("B", "01")}})
        digest = s.digest_of(out)[1]
        code, out = run.call("propose", "approval=%s" % ("0" * 64))
        self.assertEqual(code, 1, out)
        self.assertTrue(out.startswith("STOP"), out)
        self.assertEqual(run.repo.head(), head)
        code, out = run.next()
        self.assertEqual(code, 1, out)
        code, out = run.call("propose", "approval=%s" % digest)
        self.assertEqual(code, 0, out)
        self.assertIn("COMMITTED Block Flow change %s" % digest, out)

    # A proposed ticket whose number is taken, whose header has `Floor:`, or that edits an existing ticket:
    # forbidden. A proposed ticket that breaks the plan check (a cycle, an unknown blocker): forbidden.
    def test_forbidden_tickets(self):
        cases = {
            "number taken": {"01-other.md": s.Run.ticket("Other", "—")},
            "edits an existing ticket": {"01-a.md": s.Run.ticket("A changed", "—")},
            "unknown blocker": {"02-b.md": s.Run.ticket("B", "09")},
        }
        for name, tickets in cases.items():
            with self.subTest(case=name):
                run = self.run_with()
                code, out = run.propose({"reason": "A ticket.", "flow": run.read_flow(), "tickets": tickets})
                self.assertEqual(code, 1, out)
                self.assertRegex(out, r"(?m)^REFUSED forbidden [0-9a-f]{64}: \S")


@s.requires_blocks
class BlocksCommands(unittest.TestCase):
    # `blocks diff FILE|-` -> `{"mode", "class", "changes"}`; a flow whose `flow` is not a mode -> code
    # `no_template`.
    def test_blocks_diff(self):
        code, out, err = s.cli(s.ROOT, "blocks", "diff", "-", stdin=json.dumps(s.example_flow()))
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        self.assertEqual((data["mode"], data["class"]), ("careful", "stricter"))
        self.assertTrue(data["changes"])
        for change in data["changes"]:
            self.assertIn("class", change)
        flow = s.mode_flow("careful")
        flow["flow"] = "not-a-mode"
        code, out, err = s.cli(s.ROOT, "blocks", "diff", "-", stdin=json.dumps(flow))
        self.assertEqual(code, 2, out)
        self.assertEqual(json.loads(err)["error"]["code"], "no_template")

    # `blocks pending FEATURE` -> `{"decisions": [...], "change": null | {...}}`.
    def test_blocks_pending_with_nothing_waiting(self):
        run = s.Run(self, tickets=ONE, flow=s.flow_with(s.EXAMPLE_STEPS))
        run.start()
        code, out, err = run.blocks("pending", "f")
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out), {"decisions": [], "change": None})
        run.propose({"reason": "One more ticket.", "flow": run.read_flow(),
                     "tickets": {"02-b.md": s.Run.ticket("B", "01")}})
        code, out, err = run.blocks("pending", "f")
        self.assertEqual(code, 0, err)
        change = json.loads(out)["change"]
        for key in ("digest", "class", "summary", "approve", "discard"):
            self.assertIn(key, change)
        self.assertEqual(change["class"], "scope")
        self.assertIn("--approve %s" % change["digest"], change["approve"])
        self.assertIn("--discard %s" % change["digest"], change["discard"])


if __name__ == "__main__":
    unittest.main()
