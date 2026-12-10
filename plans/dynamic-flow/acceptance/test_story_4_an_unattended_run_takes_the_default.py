"""Story 4: an unattended run takes the default of every `ask_human` step."""

import unittest

import dynflow_support as s

T1 = "plans/f/tasks/01-a.md"


def confirm_run(test, auto, **env):
    run = s.Run(test, tickets=(("01-a", "A", "—", ()),), flow=s.flow_with([s.confirm_step("before_build")]))
    run.start(auto=auto, **env)
    return run


@s.requires_blocks
class UnattendedRun(unittest.TestCase):
    # With `FLOW_AUTO=1` on `start` (or `FLOW_DRIVER=agent`), a flow whose `ask_human` step hangs at
    # `before_build` hands out `BUILD` directly; the log has `BLOCK-AUTO` once and
    # `BLOCK-ROUTE <step> <default> default`.
    def test_flow_auto_takes_the_default_without_asking(self):
        run = confirm_run(self, auto=True)
        code, out = run.next(0)
        self.assertTrue(out.startswith("BUILD %s " % T1), out)
        events = [text for _, text in run.log_events()]
        self.assertEqual(events.count("BLOCK-AUTO"), 1, run.log())
        self.assertTrue(run.has_event("BLOCK-ROUTE confirm go default"), run.log())

    def test_flow_driver_agent_takes_the_default_without_asking(self):
        run = confirm_run(self, auto=False, FLOW_DRIVER="agent")
        code, out = run.next(0)
        self.assertTrue(out.startswith("BUILD %s " % T1), out)
        self.assertTrue(run.has_event("BLOCK-ROUTE confirm go default"), run.log())

    # Without it, the same flow prints `ASK-HUMAN <ticket> <step>`, and `decide <step> <file>` with the user's pick
    # prints `OK <step> <option>` and logs `BLOCK-ROUTE <step> <option> user`.
    def test_without_auto_the_step_asks_and_the_users_pick_is_recorded(self):
        run = confirm_run(self, auto=False)
        code, out = run.next(0)
        self.assertRegex(out, r"^ASK-HUMAN \S*01\S* confirm$")
        self.assertFalse(run.has_event("BLOCK-AUTO"), run.log())
        code, card = run.decide("confirm", "prompt")
        self.assertEqual(code, 0, card)
        self.assertIn("Build this ticket now?", card)
        self.assertEqual(run.decide("confirm", "DECIDE: go the user said yes\n"), (0, "OK confirm go"))
        self.assertTrue(run.has_event("BLOCK-ROUTE confirm go user"), run.log())
        code, out = run.next(0)
        self.assertTrue(out.startswith("BUILD %s " % T1), out)

    # Under auto, a `decide` step still asks its role (`DECIDE ...`): only `ask_human` takes its default unasked.
    def test_under_auto_a_decide_step_still_asks_its_role(self):
        decide = {"id": "next-move", "type": "decide", "version": 2, "at": "before_build",
                  "inputs": {"by": "flow-architect", "question": "Build this ticket now?",
                             "options": [{"id": "go", "label": "Go on", "then": []},
                                         {"id": "halt", "label": "Stop for the user", "then": ["stop"]}],
                             "default": "go", "max": 1},
                  "reason": "A fresh architect says whether the build may start."}
        run = s.Run(self, tickets=(("01-a", "A", "—", ()),), flow=s.flow_with([decide]))
        run.start(auto=True)
        code, out = run.next(0)
        self.assertRegex(out, r"^DECIDE flow-architect \S*01\S* next-move$")


if __name__ == "__main__":
    unittest.main()
