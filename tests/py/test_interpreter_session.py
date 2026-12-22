"""The session handoff and plan repair run as the program's run steps: the document decides when and whether."""

import shutil
import sys
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import helpers
from helpers import ROOT

sys.path.insert(0, str(ROOT))
from skywrights.conductor import guards, interpreter, repair
from skywrights.conductor.errors import Stop
from skywrights.plan.mode_steps import mode_flow_v3
from skywrights.plan.step_program import compile_program

NO_REPAIR = "this mode has no plan_repair step"


class Fake:
    """Just enough of a conductor for the handoff, the relay and the repair gates."""

    def __init__(self, per_session=4, session_done=0, given=False, relay_handoff=""):
        self.per_session = per_session
        self.settings = SimpleNamespace(mode="fix", per_session_given=given)
        self.all = {}
        self.values = {"session_done": session_done, "relay_handoff": relay_handoff}
        self.events = []
        self.plan = Path(tempfile.gettempdir())

    def num(self, key):
        return int(self.values.get(key) or 0)

    def get(self, key, default=""):
        return self.values.get(key, default)

    def log(self, event):
        self.events.append(event)

    def check_owner(self):
        return None

    def handoff(self):
        return "HANDOFF flow f"

    def emit(self, line):
        return line


def flow_with(repair_step=True):
    flow = deepcopy(mode_flow_v3("fix"))
    if not repair_step:
        flow["steps"] = [s for s in flow["steps"] if s["type"] != "plan_repair"]
    return flow


def approved(flow):
    return mock.patch.object(interpreter, "program_for", return_value=compile_program(flow))


class HandoffTest(unittest.TestCase):
    def pick(self, c, busy=()):
        return guards.before_ticket(c, busy=busy, only=("session",))

    def test_the_template_hands_off_after_the_modes_limit(self):
        self.assertEqual(self.pick(Fake(per_session=2, session_done=2)), "HANDOFF flow f")
        self.assertIsNone(self.pick(Fake(per_session=0, session_done=9)))

    def test_a_relay_session_hands_off_after_each_phase(self):
        self.assertEqual(guards.after_phase(Fake(relay_handoff="1")), "HANDOFF flow f")
        self.assertIsNone(guards.after_phase(Fake()))


class RepairTest(unittest.TestCase):
    def test_a_flow_without_plan_repair_refuses_the_repair_prompt(self):
        with approved(flow_with(repair_step=False)):
            with self.assertRaises(Stop) as err:
                guards.replan_prompt(Fake(), "repair")
        self.assertEqual(str(err.exception), NO_REPAIR)

    def test_a_flow_without_plan_repair_refuses_the_repair_check(self):
        with approved(flow_with(repair_step=False)):
            with self.assertRaises(Stop) as err:
                repair.repair_check(Fake())
        self.assertEqual(str(err.exception), NO_REPAIR)

    def test_a_flow_without_plan_repair_accepts_no_repair_commit(self):
        with approved(flow_with(repair_step=False)), mock.patch.object(repair, "finish_parking") as parking:
            self.assertIsNone(guards.after_repair(Fake()))
        parking.assert_not_called()

    def test_the_template_accepts_the_repair_commit(self):
        with mock.patch.object(repair, "finish_parking") as parking, mock.patch.object(
                repair, "finish_replay", return_value=False):
            self.assertIsNone(guards.after_repair(Fake()))
        parking.assert_called_once()

    def test_the_template_does_not_refuse_the_repair_prompt_for_a_missing_step(self):
        with self.assertRaises(Stop) as err:
            guards.replan_prompt(Fake(), "bogus")
        self.assertNotEqual(str(err.exception), NO_REPAIR)


class TemplateRunTest(unittest.TestCase):
    """A real run of the template: the repair prompt is handed out."""

    def setUp(self):
        self.repo = helpers.Repo()
        self.addCleanup(self.repo.close)
        for folder in ("agents", "guides"):
            shutil.copytree(str(ROOT / folder), str(self.repo.path(folder)))
        self.repo.path(".gitignore").write_text("__pycache__/\n", encoding="utf-8")
        self.repo.commit("layout")

    def test_the_repair_prompt_is_handed_out_while_a_ticket_is_in_progress(self):
        rc, out = self.repo.flow("next")
        self.assertTrue(out.startswith("BUILD "), out)
        rc, out = self.repo.flow("replan-prompt", "repair")
        self.assertEqual(rc, 0, out)
        self.assertIn("repair_sha", self.repo.state())


if __name__ == "__main__":
    unittest.main()
