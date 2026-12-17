"""The ticket's smoke, gate and checks run as the program's ticket steps, in the document's order."""

import sys
import unittest
from copy import deepcopy
from dataclasses import replace
from types import SimpleNamespace
from unittest import mock

from helpers import ROOT

sys.path.insert(0, str(ROOT))
from feature_flow.conductor import buildchecks, guards, interpreter
from feature_flow.conductor.errors import Stop
from feature_flow.conductor.handlers import HANDLERS
from feature_flow.plan.block_modes_v3 import mode_flow_v3
from feature_flow.plan.block_program import compile_program

EVENTS = {"gate": ("GATE-FULL", "GATE-PASS"), "floor-guard": ("GUARD-PASS",), "footprint": ("CHANGED",),
          "done-when": ("DONEWHEN-PASS",), "ticket-acceptance": ("ACCEPT-TICKET-PASS",), "test-first": ()}


class Fake:
    def __init__(self, gate_on=True, checkpoint=False, quick=False):
        self.events, self.gate_on, self.all = [], gate_on, {}
        self.settings = SimpleNamespace(mode="careful")
        self.checkpoint, self.quick = checkpoint, quick

    def log(self, event):
        self.events.append(event)

    def checkpointing(self):
        return self.checkpoint

    def has_quick(self):
        return self.quick


def checks_patched(c, ran, fail=None):
    """Replace each real check class by one that logs its events and records its name."""
    def make(name):
        def build(*args, **kwargs):
            def run(_c):
                ran.append(name)
                for event in EVENTS[name]:
                    c.log(event)
                if name == fail:
                    return name, "report of %s" % name, []
                return None, "", ["note of %s" % name]
            return SimpleNamespace(run=run)
        return build
    names = {"gate": "Gate", "floor-guard": "FloorGuard", "footprint": "Footprint", "done-when": "DoneWhen",
             "ticket-acceptance": "TicketAcceptance", "test-first": "TestFirst"}
    return mock.patch.multiple(buildchecks, **{cls: make(name) for name, cls in names.items()})


def approved(flow):
    return replace(compile_program(flow), approved=True)


def swapped():
    flow = mode_flow_v3("careful")
    names = next(s for s in flow["steps"] if s["type"] == "for_each_ticket")["inputs"]["steps"]
    one, two = names.index("done-when"), names.index("ticket-acceptance")
    names[one], names[two] = names[two], names[one]
    return flow


class TicketStepsTest(unittest.TestCase):
    def run_walk(self, program=None, fail=None, **kwargs):
        c, ran = Fake(**kwargs), []
        with checks_patched(c, ran, fail):
            if program is None:
                result = buildchecks.walk(c)
            else:
                with mock.patch.object(interpreter, "program_for", return_value=program):
                    result = buildchecks.walk(c)
        return c, ran, result

    def test_a_swapped_flow_runs_done_when_after_the_ticket_acceptance(self):
        c, ran, result = self.run_walk(approved(swapped()))
        self.assertEqual(result[0], None)
        self.assertEqual(ran, ["gate", "floor-guard", "footprint", "ticket-acceptance", "done-when", "test-first"])
        events = c.events
        self.assertLess(events.index("ACCEPT-TICKET-PASS"), events.index("DONEWHEN-PASS"))
        self.assertLess(events.index("BLOCK-STEP ticket-acceptance"), events.index("BLOCK-STEP done-when"))

    def test_the_template_runs_in_todays_order_and_collects_the_notes(self):
        c, ran, result = self.run_walk()
        self.assertEqual(ran, ["gate", "floor-guard", "footprint", "done-when", "ticket-acceptance", "test-first"])
        self.assertEqual(result[2], ["note of %s" % name for name in ran])
        self.assertFalse([e for e in c.events if e.startswith("BLOCK-STEP")])

    def test_an_approved_template_logs_the_same_events_apart_from_block_step(self):
        plain, _, first = self.run_walk()
        flowed, _, second = self.run_walk(approved(mode_flow_v3("careful")))
        self.assertEqual([e for e in flowed.events if not e.startswith("BLOCK-STEP")], plain.events)
        self.assertEqual(first, second)
        self.assertEqual(len([e for e in flowed.events if e.startswith("BLOCK-STEP")]), 6)

    def test_without_the_gate_only_the_floor_checks_run(self):
        _, ran, _ = self.run_walk(gate_on=False)
        self.assertEqual(ran, ["floor-guard", "footprint"])

    def test_a_checkpointed_ticket_gets_the_cheap_checks(self):
        _, ran, _ = self.run_walk(checkpoint=True, quick=True)
        self.assertEqual(ran, ["gate", "floor-guard", "footprint", "test-first"])
        _, ran, _ = self.run_walk(checkpoint=True)
        self.assertEqual(ran, ["floor-guard", "footprint", "test-first"])

    def test_feature_runs_one_ticket_gate_and_leaves_the_batch_gate_to_the_scheduler(self):
        program = approved(mode_flow_v3("feature"))
        for checkpoint in (True, False):
            with self.subTest(checkpoint=checkpoint):
                c, ran, result = self.run_walk(program, checkpoint=checkpoint, quick=True)
                self.assertIsNone(result[0])
                self.assertEqual(ran.count("gate"), 1)
                self.assertIn("BLOCK-STEP quick-gate", c.events)
                self.assertNotIn("BLOCK-STEP checkpoint", c.events)
                self.assertEqual(ran.count("test-first"), 1)
                self.assertEqual(ran, ["gate", "floor-guard", "footprint",
                                       *([] if checkpoint else ["done-when", "ticket-acceptance"]), "test-first"])
        _, ran, result = self.run_walk(program, fail="gate", checkpoint=True, quick=True)
        self.assertEqual(ran, ["gate"])
        self.assertEqual(result[0], "gate")

    def test_a_failing_floor_guard_sends_the_ticket_back(self):
        c, ran, result = self.run_walk(approved(mode_flow_v3("careful")), fail="floor-guard")
        self.assertEqual(result, ("floor-guard", "report of floor-guard", []))
        self.assertEqual(ran, ["gate", "floor-guard"])
        self.assertEqual(c.events[-1], "BLOCK-STEP floor-guard")

    def test_a_registered_extra_check_is_left_to_the_routes(self):
        extra = {"id": "lint-x", "type": "run_check", "inputs": {"check_id": "lint-x"}}
        ran = []
        c = Fake()
        with checks_patched(c, ran):
            self.assertIsNone(HANDLERS[("ticket", "run_check")](c, extra, {"stage": "judge"}))
        self.assertEqual(ran, [])

    def test_the_belt_stops_a_program_that_omits_the_floor_guard(self):
        flow = deepcopy(mode_flow_v3("careful"))
        loop = next(s for s in flow["steps"] if s["type"] == "for_each_ticket")
        loop["inputs"]["steps"].remove("floor-guard")
        with self.assertRaises(Stop) as err:
            self.run_walk(approved(flow))
        self.assertIn("Block Flow ticket step floor-guard was not reached", str(err.exception))

    def test_the_smoke_runs_at_the_start_stage_only(self):
        c = Fake()
        with mock.patch.object(guards, "run_smoke") as smoke, mock.patch.object(
                guards, "smoke_command", return_value="x"):
            self.assertIsNone(guards.before_ticket(c, stage="start"))
            smoke.assert_called_once_with(c)
            self.assertIsNone(guards.before_ticket(c, stage="pick", only=("smoke",)))
            smoke.assert_called_once_with(c)
            ran = []
            with checks_patched(c, ran):
                buildchecks.walk(c)
            smoke.assert_called_once_with(c)


if __name__ == "__main__":
    unittest.main()
