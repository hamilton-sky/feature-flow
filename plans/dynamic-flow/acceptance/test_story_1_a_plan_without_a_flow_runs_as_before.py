"""Story 1: a plan without a flow (or with a version 1 one) runs as before.

The golden runs (`tests/py/test_golden.py`, `git diff --exit-code 814d790 -- tests/py/golden`) already pass on
0.49.0, so they cannot tell built from not built and are not repeated here. Each test below pins the version 1
behaviour next to the version 2 behaviour of the same plan, so it fails until version 2 exists.
"""

import unittest

import dynflow_support as s


def v1_check_step():
    return {"id": "migration-check", "type": "run_check", "version": 1, "inputs": {"check_id": "migration"},
            "needs": ["tickets"], "reason": "Verify the migration once every ticket is resolved."}


def v1_command_step():
    return {"id": "shell-step", "type": "command", "version": 1,
            "inputs": {"shell": "echo hi", "timeout_seconds": 1}, "needs": ["tickets"],
            "reason": "A command step is not admitted."}


@s.requires_blocks
class PlanWithoutFlow(unittest.TestCase):
    # `feature-flow blocks validate` of a version 1 flow prints the same JSON as 0.49.0 (its `checks` stay
    # `["schema", "local_graph"]`).
    def test_version_1_validate_keeps_its_checks_and_version_2_adds_the_floor(self):
        code, result = s.validate(s.mode_flow("careful", version=1))
        self.assertEqual(code, 0)
        self.assertEqual(result, {"valid": True, "checks": ["schema", "local_graph"], "issues": []})
        code, result = s.validate(s.mode_flow("careful", version=2))
        self.assertEqual(code, 0, result)
        self.assertEqual(result["checks"], ["schema", "local_graph", "floor"])

    # A plan with a version 1 `flow.json` that appends a `run_check` behaves as in 0.49.0: the same lines, the same
    # version 1 `block_run` evidence, the same `blocks progress` JSON (no `routes`, `changes` or `pending` keys).
    def test_version_1_progress_has_no_routes_changes_or_pending(self):
        one = (("01-a", "A", "—", ()),)
        v1 = s.Run(self, tickets=one, checks=("migration",),
                   flow=s.flow_with([], version=1))
        flow = v1.read_flow()
        flow["steps"].append(v1_check_step())
        s.step_of(flow, "build-approved")["inputs"]["then"].append("migration-check")
        v1.write_flow(flow)
        v1.repo.commit("plan: v1 flow")
        v1.start()
        self.assertTrue(v1.drive_to_end().startswith("DONE"))
        old = v1.progress()
        for key in ("routes", "changes", "pending", "current_step"):
            self.assertNotIn(key, old)
        self.assertEqual(v1.marks(), ["migration"])
        self.assertFalse([event for _, event in v1.log_events() if event.startswith("BLOCK-ROUTE")])

        v2 = s.Run(self, tickets=one, flow=s.mode_flow("careful", version=2))
        v2.start()
        self.assertTrue(v2.drive_to_end().startswith("DONE"))
        new = v2.progress()
        for key in ("routes", "changes", "pending", "current_step"):
            self.assertIn(key, new)

    # A version 1 flow that appends a `command` step still stops `start` with `unsupported Block Flow step`.
    def test_version_1_command_step_still_stops_start(self):
        run = s.Run(self, tickets=(("01-a", "A", "—", ()),), flow=s.mode_flow("careful", version=1))
        flow = run.read_flow()
        flow["steps"].append(v1_command_step())
        s.step_of(flow, "build-approved")["inputs"]["then"].append("shell-step")
        run.write_flow(flow)
        run.repo.commit("plan: command step")
        code, out = run.call("start")
        self.assertNotEqual(code, 0, out)
        self.assertIn("unsupported Block Flow step", out)
        # the same plan as a version 2 flow with a boundary step it does admit starts
        ok = s.Run(self, tickets=(("01-a", "A", "—", ()),),
                   flow=s.flow_with([s.confirm_step("before_build")]))
        code, out = ok.call("start", FLOW_AUTO="1")
        self.assertEqual(code, 0, out)
        self.assertTrue(out.startswith("OK "), out)


if __name__ == "__main__":
    unittest.main()
