"""The ticket steps that hand a task to an agent have a handler and hand nothing out themselves."""

import sys
import unittest

from helpers import ROOT

sys.path.insert(0, str(ROOT))
from skywrights.conductor.handlers import HANDLERS, ticket_agents


class AgentSteps(unittest.TestCase):
    def test_the_handlers_are_registered_for_the_four_ticket_types(self):
        for kind in ("scout", "consult", "agent", "review"):
            self.assertIs(HANDLERS[("ticket", kind)], ticket_agents.HANDLES[("ticket", kind)])

    def test_each_hands_out_nothing_at_any_stage(self):
        step = {"id": "ticket-ask", "type": "consult", "inputs": {"role": "architect", "question": "q"}}
        for kind in ("scout", "consult", "agent", "review"):
            for stage in ("build", "review", "judge"):
                self.assertIsNone(HANDLERS[("ticket", kind)](None, step, {"stage": stage}))


if __name__ == "__main__":
    unittest.main()
