"""Required ticket checks follow the approved cadence across build schedulers."""

import json
import sys
import unittest

from helpers import ROOT
from test_golden import CHECK, Session
sys.path.insert(0, str(ROOT))
from feature_flow.plan.block_modes_v3 import mode_flow_v3


class VerificationCadence(unittest.TestCase):
    def test_gate_each_runs_the_failing_done_when_check_before_review(self):
        plan = (
            ("01-a", "A", "—", ["Level: 2", "Touches: a.txt"]),
            ("02-b", "B", "—", ["Level: 2", "Touches: b.txt"]),
        )
        cases = [
            ("feature", {}, False),
            ("small", {"FLOW_BATCH": "1"}, False),
            ("feature", {"FLOW_LANES": "2"}, False),
            ("small", {"FLOW_FAST": "1", "FLOW_BATCH": "2"}, False),
            ("feature", {"FLOW_BATCH": "1"}, True),
        ]
        for mode, scheduler, custom in cases:
            with self.subTest(mode=mode, scheduler=scheduler, custom=custom):
                session = Session(self, plan, commands=f"Mode: {mode}\nGate: each\n",
                                  FLOW_SCOUTS="off", FLOW_TICKETS_PER_SESSION="99", **scheduler)
                first = "plans/f/tasks/01-a.md"
                ticket = session.repo.path(first).read_text()
                session.write(first, ticket.replace(CHECK, "```check\n$ exit 1\n```\n\n"))
                if custom:
                    flow = mode_flow_v3(mode)
                    next(step for step in flow["steps"] if step["id"] == "tester")["inputs"]["after_ticket"] = "01"
                    session.write("plans/f/flow.json", json.dumps(flow))
                session.repo.commit("approve the failing check")
                self.assertTrue(session.start().startswith("OK "))
                rc, action = session.call("next")
                self.assertEqual(rc, 0, action)
                self.assertTrue(action.startswith("BUILD "), action)
                lane = action.split()[4] if scheduler.get("FLOW_LANES") else None
                session.build(first, {"a.txt": "change\n"}, lane=lane)
                if scheduler.get("FLOW_BATCH") == "2":
                    self.assertIn("BATCH 2", session.repo.log())
                    session.build("plans/f/tasks/02-b.md", {"b.txt": "change\n"})
                session.call("next", *([lane] if lane else []))
                self.assertIn("DONEWHEN-FAIL", session.repo.log())
