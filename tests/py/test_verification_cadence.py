"""Required ticket checks follow the approved cadence across build schedulers."""

import sys
import unittest

from helpers import ROOT
from test_golden import CHECK, Session
sys.path.insert(0, str(ROOT))


class VerificationCadence(unittest.TestCase):
    def test_gate_each_runs_the_failing_done_when_check_before_review(self):
        plan = (
            ("01-a", "A", "—", ["Level: 2", "Touches: a.txt"]),
            ("02-b", "B", "—", ["Level: 2", "Touches: b.txt"]),
        )
        cases = [
            ("feature", {}, False),
            ("small", {"batch": "1"}, False),
            ("feature", {"lanes": "2"}, False),
            ("small", {"fast": "1", "batch": "2"}, False),
        ]
        for mode, scheduler, custom in cases:
            with self.subTest(mode=mode, scheduler=scheduler, custom=custom):
                session = Session(self, plan, commands=f"Mode: {mode}\nGate: each\n",
                                  scouts="off", tickets_per_session="99", **scheduler)
                first = "plans/f/tasks/01-a.md"
                ticket = session.repo.path(first).read_text()
                session.write(first, ticket.replace(CHECK, "```check\n$ exit 1\n```\n\n"))
                session.repo.commit("approve the failing check")
                self.assertTrue(session.start().startswith("OK "))
                rc, action = session.call("next")
                self.assertEqual(rc, 0, action)
                self.assertTrue(action.startswith("BUILD "), action)
                lane = action.split()[4] if scheduler.get("lanes") else None
                session.build(first, {"a.txt": "change\n"}, lane=lane)
                if scheduler.get("batch") == "2":
                    self.assertIn("BATCH 2", session.repo.log())
                    session.build("plans/f/tasks/02-b.md", {"b.txt": "change\n"})
                session.call("next", *([lane] if lane else []))
                self.assertIn("DONEWHEN-FAIL", session.repo.log())
