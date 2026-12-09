"""Story 3: a fresh read-only role decides after two failures (`when` `failures` at `on_fail` -> `decide`)."""

import re
import unittest

import dynflow_support as s

T1 = "plans/f/tasks/01-a.md"
FIRST_FAIL = "SPEC\n\n1. blocker work-01-a.txt: wrong - write it again\n\nREVIEW: FAIL\n"


def fail_twice(run):
    """Build and fail the first ticket's review twice. Returns the `next` output after the second failure."""
    run.next(0)
    run.build(T1)
    run.next(0)
    run.verdict(FIRST_FAIL)
    code, out = run.next(0)
    assert out.startswith("BUILD %s " % T1), out
    run.build(T1)
    run.next(0)
    run.verdict(FIRST_FAIL)
    return run.next()


def decide_run(test, extra_steps=(), **kwargs):
    run = s.Run(test, tickets=(("01-a", "A", "—", ()),), flow=s.flow_with(list(extra_steps) or s.EXAMPLE_STEPS),
                **kwargs)
    run.start()
    return run


@s.requires_blocks
class FreshRoleDecides(unittest.TestCase):
    # The second time a ticket is sent back `next` prints `DECIDE flow-architect <ticket> next-move`, not `BUILD`.
    def test_second_send_back_prints_decide_not_build(self):
        run = decide_run(self)
        code, out = fail_twice(run)
        self.assertEqual(code, 0, out)
        self.assertRegex(out, r"^DECIDE flow-architect \S*01\S* next-move$")

    # `decide next-move prompt` prints the question, each option's id and label, the default and the measured
    # facts, and asks for a reply ending with one line `DECIDE: <option id> <reason>`.
    def test_decide_prompt_shows_question_options_default_and_facts(self):
        run = decide_run(self)
        fail_twice(run)
        code, out = run.decide("next-move", "prompt")
        self.assertEqual(code, 0, out)
        self.assertIn("This ticket failed twice. What next?", out)
        for option, label in (("rebuild", "Build again with the findings"), ("consult", "Ask the product owner first"),
                              ("halt", "Stop for the user")):
            self.assertIn(option, out)
            self.assertIn(label, out)
        self.assertRegex(out, r"(?i)default[^\n]*halt")
        self.assertIn("failures", out)
        self.assertIn("DECIDE: <option id> <reason>", out)

    # `decide next-move <file>` with a reply ending `DECIDE: rebuild Build again with the findings` prints
    # `OK next-move rebuild` and exits 0, and the next `next` prints `BUILD <ticket> ...`; the log has
    # `BLOCK-ROUTE next-move rebuild flow-architect`.
    def test_a_valid_pick_is_followed(self):
        run = decide_run(self)
        fail_twice(run)
        code, out = run.decide("next-move", "The plan is sound; the code missed it.\n\n"
                                            "DECIDE: rebuild Build again with the findings\n")
        self.assertEqual((code, out), (0, "OK next-move rebuild"))
        code, out = run.next(0)
        self.assertTrue(out.startswith("BUILD %s " % T1), out)
        self.assertTrue(run.has_event("BLOCK-ROUTE next-move rebuild flow-architect", "01"), run.log())

    # A reply whose pick is not an option id (`DECIDE: teleport ...`) makes `decide` print a line starting `STOP`
    # that names the options and exit 1; every later `next` exits 1 with a `STOP` naming the step, until a valid
    # pick is given with `decide`.
    def test_a_pick_outside_the_options_stops_the_run_until_a_valid_pick(self):
        run = decide_run(self)
        fail_twice(run)
        code, out = run.decide("next-move", "DECIDE: teleport somewhere else\n")
        self.assertEqual(code, 1, out)
        stop = [line for line in out.splitlines() if line.startswith("STOP")]
        self.assertTrue(stop, out)
        for option in ("rebuild", "consult", "halt"):
            self.assertIn(option, stop[0])
        for _ in range(2):
            code, out = run.next()
            self.assertEqual(code, 1, out)
            self.assertTrue(out.startswith("STOP"), out)
            self.assertIn("next-move", out)
        code, out = run.decide("next-move", "DECIDE: rebuild try again\n")
        self.assertEqual((code, out), (0, "OK next-move rebuild"))
        code, out = run.next(0)
        self.assertTrue(out.startswith("BUILD %s " % T1), out)

    # Once the step has asked `max` times for a ticket, it takes its `default` without asking, logged as
    # `BLOCK-ROUTE next-move halt limit`.
    def test_after_max_asks_the_step_takes_its_default(self):
        before_build = {"id": "retry-check", "type": "when", "version": 2, "at": "before_build",
                        "inputs": {"condition": {"failures": {"at_least": 1}}, "then": ["next-move"]},
                        "reason": "A failed ticket gets a fresh architect's pick before it is built again."}
        run = decide_run(self, [before_build, s.NEXT_MOVE, s.ASK_PO])
        run.next(0)
        run.build(T1)
        run.next(0)
        run.verdict(FIRST_FAIL)
        code, out = run.next(0)
        self.assertRegex(out, r"^DECIDE flow-architect \S*01\S* next-move$")
        self.assertEqual(run.decide("next-move", "DECIDE: rebuild again\n"), (0, "OK next-move rebuild"))
        code, out = run.next(0)
        self.assertTrue(out.startswith("BUILD %s " % T1), out)
        run.build(T1)
        run.next(0)
        run.verdict(FIRST_FAIL)
        code, out = run.next()
        self.assertEqual(code, 1, out)
        self.assertTrue(out.startswith("STOP"), out)  # the default is `halt`, which stops for the user
        self.assertTrue(run.has_event("BLOCK-ROUTE next-move halt limit", "01"), run.log())


if __name__ == "__main__":
    unittest.main()
