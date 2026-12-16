"""A ticket's scouts, consults, builder and review run as the program's ticket steps."""

import json
import sys
import unittest
from copy import deepcopy
from importlib.util import find_spec
from types import SimpleNamespace
from unittest import mock

from helpers import ROOT

sys.path.insert(0, str(ROOT))
from test_golden import PASS, SPEC, T1, Session
from feature_flow.conductor import interpreter
from feature_flow.conductor.handlers import HANDLERS, ticket_agents
from feature_flow.infra.block_evidence import KEY
from feature_flow.plan.block_modes_v3 import mode_flow_v3

PLAN = (("01-a", "A", "—", ["Level: 2"]),)
CONSULT = {"id": "consult-before-review", "type": "consult", "version": 3, "reason": "The design needs a second look.",
           "inputs": {"role": "architect", "question": "Is the module boundary of this ticket right?"}}


def with_consult(flow):
    flow = deepcopy(flow)
    names = next(s for s in flow["steps"] if s["id"] == "tickets")["inputs"]["steps"]
    review = next(s for s in flow["steps"] if s["id"] == "ticket-review")
    new = dict(deepcopy(CONSULT), needs=list(review.get("needs", [])))
    review["needs"] = [new["id"]]
    names.insert(names.index("ticket-review"), new["id"])
    flow["steps"].append(new)
    return flow


def played(test, flow, mode="careful"):
    """The lines a careful session printed up to DONE, and the log events, for a document (or none)."""
    s = Session(test, PLAN, commands="Mode: %s\n" % mode, spec=SPEC, FLOW_TICKETS_PER_SESSION="99", FLOW_SCOUTS="off")
    if flow is not None:
        s.write("plans/f/flow.json", json.dumps(flow, indent=2) + "\n")
        s.repo.commit("plan(f): approve flow")
    s.start()
    lines = []
    for _ in range(20):
        rc, out = s.call("next")
        first = out.splitlines()[0]
        lines.append(first)
        kind = first.split()[0]
        if kind == "BUILD":
            s.build(first.split()[1], {"work.txt": "work\n", "feature.txt": "done\n"})
        elif kind == "REVIEW":
            s.verdict((PASS, PASS) if first.endswith(" pair") else PASS)
        elif kind == "ASK":
            s.verdict("## Answer\n\nKeep it.\n\nANSWER: GIVEN\n")
        else:
            break
    events = [line.split(",", 2)[2] for line in s.repo.log().splitlines() if line.count(",") >= 2]
    return lines, events


def shape(lines):
    return [line.split()[0] for line in lines]


@unittest.skipUnless(find_spec("jsonschema"), "requires the optional blocks extra")
class TicketAgentsSession(unittest.TestCase):
    def test_the_template_as_flow_json_prints_the_same_lines_as_no_flow(self):
        plain, _ = played(self, None)
        flowed, events = played(self, mode_flow_v3("careful"))
        self.assertEqual([l.split()[0] for l in flowed], [l.split()[0] for l in plain])
        self.assertEqual(shape(flowed)[:2], ["BUILD", "REVIEW"])
        self.assertIn("BLOCK-STEP build", events)
        self.assertIn("BLOCK-STEP ticket-review", events)

    def test_a_consult_before_the_review_prints_ask_between_the_checks_and_the_review(self):
        lines, events = played(self, with_consult(mode_flow_v3("careful")))
        self.assertEqual(shape(lines)[:3], ["BUILD", "ASK", "REVIEW"], lines)
        self.assertEqual(lines[1].split()[:4], ["ASK", "architect", T1, "01"])
        self.assertEqual(shape(lines).count("ASK"), 1)
        self.assertLess(events.index("BLOCK-STEP consult-before-review"), events.index("BLOCK-STEP ticket-review"))

    def test_the_same_flow_without_the_step_prints_no_ask(self):
        lines, _ = played(self, mode_flow_v3("careful"))
        self.assertNotIn("ASK", shape(lines))

    def test_a_builders_own_ask_still_goes_to_its_consultant(self):
        s = Session(self, PLAN, commands="Mode: careful\n", spec=SPEC, FLOW_TICKETS_PER_SESSION="99", FLOW_SCOUTS="off")
        s.write("plans/f/flow.json", json.dumps(mode_flow_v3("careful")) + "\n")
        s.repo.commit("plan(f): approve flow")
        s.start()
        self.assertTrue(s.call("next")[1].startswith("BUILD"))
        s.append(T1, "\n## Ask: architect\n\nShould the cache live in a/ or b/?\n")
        self.assertEqual(s.call("next")[1].split()[:2], ["ASK", "architect"])
        s.verdict("## Answer\n\nIn a/.\n\nANSWER: GIVEN\n")
        self.assertTrue(s.call("next")[1].startswith("BUILD"))


class Fake:
    def __init__(self, scouts_on=True, flow=None):
        self.scouts_on, self.all, self.events = scouts_on, {KEY: "x"} if flow else {}, []
        self.settings = SimpleNamespace(mode="careful")
        self.flow = flow

    def log(self, event):
        self.events.append(event)


class ScoutSteps(unittest.TestCase):
    def program(self, flow):
        from dataclasses import replace
        from feature_flow.plan.block_program import compile_program

        return replace(compile_program(flow), approved=True)

    def on(self, fake, flow, phase):
        with mock.patch.object(interpreter, "program_for", return_value=self.program(flow)):
            return ticket_agents.scouts_on(fake, phase)

    def test_the_handlers_are_registered_for_the_four_ticket_types(self):
        for kind in ("scout", "consult", "agent", "review"):
            self.assertIs(HANDLERS[("ticket", kind)], ticket_agents.HANDLES[("ticket", kind)])

    def test_by_mode_follows_the_scout_settings_and_a_mode_with_scouts_off_stays_off(self):
        flow = mode_flow_v3("careful")
        self.assertTrue(self.on(Fake(True, flow), flow, "build"))
        self.assertFalse(self.on(Fake(False, flow), flow, "build"))
        self.assertFalse(ticket_agents.scouts_on(Fake(False), "build"))  # no flow: the setting alone

    def test_a_switched_off_or_missing_scout_step_turns_the_phase_off(self):
        flow = deepcopy(mode_flow_v3("careful"))
        next(s for s in flow["steps"] if s["id"] == "build-scouts")["inputs"]["enabled"] = False
        self.assertFalse(self.on(Fake(True, flow), flow, "build"))
        self.assertTrue(self.on(Fake(True, flow), flow, "review"))

    def test_a_consult_step_with_the_reactive_id_hands_out_nothing(self):
        step = {"id": ticket_agents.REACTIVE, "type": "consult", "inputs": {"role": "architect", "question": "q"}}
        self.assertIsNone(ticket_agents.HANDLES[("ticket", "consult")](Fake(), step, {"stage": "review"}))


if __name__ == "__main__":
    unittest.main()
