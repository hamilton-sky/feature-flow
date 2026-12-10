"""Admit version 3 Block Flows through `start`: the template, a stricter and a looser flow, and what is refused."""

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from helpers import ROOT, Repo

sys.path.insert(0, str(ROOT))

from feature_flow.infra.block_evidence import read_progress
from feature_flow.plan import lint
from feature_flow.plan.block_modes import mode_flow
from feature_flow.plan.block_modes_v3 import mode_flow_v3

FLOW = "plans/f/flow.json"
COMMANDS = "plans/f/commands.md"
MODES = ("fix", "small", "feature", "careful", "explore")


def deep(value):
    return json.loads(json.dumps(value))


def step_of(flow, name):
    return next(step for step in flow["steps"] if step["id"] == name)


def ticket_steps(flow):
    return step_of(flow, "tickets")["inputs"]["steps"]


def scouted(mode="careful"):
    """The template with one extra read-only scout before the ticket review: stricter."""
    flow = mode_flow_v3(mode)
    target = step_of(flow, "ticket-review")
    scout = {"id": "extra-scout", "type": "scout", "version": 3, "needs": list(target["needs"]),
             "inputs": {"phase": "review", "limit": 1, "enabled": True}, "reason": "Look before the review."}
    target["needs"] = ["extra-scout"]
    ticket_steps(flow).insert(ticket_steps(flow).index("ticket-review"), "extra-scout")
    flow["steps"].append(scout)
    return flow


def gate_later():
    """The ticket gate after the Done when check: looser."""
    flow = mode_flow_v3("careful")
    gate, floor, accept = step_of(flow, "ticket-gate"), step_of(flow, "floor-guard"), step_of(flow, "ticket-acceptance")
    floor["needs"] = list(gate["needs"])
    gate["needs"] = ["done-when"]
    accept["needs"] = ["ticket-gate"]
    names = ticket_steps(flow)
    names.remove("ticket-gate")
    names.insert(names.index("done-when") + 1, "ticket-gate")
    return flow


def writer():
    flow = scouted()
    scout = step_of(flow, "extra-scout")
    scout.update(type="agent", version=1, inputs={"role": "ticket-builder", "access": "workspace"})
    scout["id"] = "extra-writer"
    step_of(flow, "ticket-review")["needs"] = ["extra-writer"]
    ticket_steps(flow)[ticket_steps(flow).index("extra-scout")] = "extra-writer"
    return flow


@unittest.skipUnless(importlib.util.find_spec("jsonschema"), "requires the optional blocks extra")
class AdmitVersionThree(unittest.TestCase):
    def setUp(self):
        self.repo = Repo(tickets=(("01-a", "Check compatibility", "—"),))
        self.addCleanup(self.repo.close)
        self.trust = "new"
        self.homes = {}
        for name in ("CLAUDE_HOME", "AGENTS_HOME", "FEATURE_FLOW_HOME"):
            directory = tempfile.TemporaryDirectory()
            self.addCleanup(directory.cleanup)
            self.homes[name] = directory.name
        shutil.copy(ROOT / "scripts" / "flow-trust.py", self.repo.path("scripts"))
        self.commands("careful")

    def commands(self, mode):
        self.repo.path(COMMANDS).write_text(
            "# Commands\n\nMode: %s\nBlock check compat: `\"%s\" -c pass`\n" % (mode, sys.executable),
            encoding="utf-8",
        )
        self.repo.commit("approve commands")

    def run_flow(self, *args, want=0):
        env = {key: value for key, value in os.environ.items() if not key.startswith("FLOW_")}
        env.update(self.homes, FLOW_TRUST=self.trust)
        result = subprocess.run(
            [sys.executable, "-I", "scripts/flow-trust.py", "f", *args], cwd=self.repo.dir, env=env,
            text=True, capture_output=True, timeout=90,
        )
        self.assertEqual(result.returncode, want, (result.stdout, result.stderr))
        lines = result.stdout.splitlines()
        if lines and lines[0].startswith("TRUST "):
            self.trust = lines.pop(0).split()[1]
        return "\n".join(lines)

    def write(self, flow):
        self.repo.path(FLOW).write_text(json.dumps(flow, indent=2) + "\n", encoding="utf-8")
        self.repo.commit("plan(f): approve flow")

    def stops(self, flow, text):
        self.write(flow)
        self.assertIn(text, self.run_flow("start", want=1))

    def admits(self, flow):
        self.write(flow)
        self.assertTrue(self.run_flow("start").startswith("OK "))

    def test_the_unchanged_template_of_each_mode_is_admitted(self):
        for mode in MODES:
            with self.subTest(mode=mode):
                self.setUp()  # a fresh repository for each mode
                if mode != "careful":
                    self.commands(mode)
                self.admits(mode_flow_v3(mode))
                self.assertEqual(read_progress(self.repo.state())["mode"], mode)

    def test_a_stricter_flow_is_admitted_with_version_two_evidence(self):
        self.admits(scouted())
        data = read_progress(self.repo.state())
        self.assertEqual((data["version"], data["mode"]), (2, "careful"))
        self.assertEqual((data["routes"], data["changes"], data["pending"]), ([], [], []))

    def test_a_looser_flow_is_admitted(self):
        self.admits(gate_later())

    def test_a_forbidden_flow_is_refused_and_names_the_step(self):
        self.stops(writer(), "Block Flow extra-writer: ")

    def test_an_invalid_flow_is_refused(self):
        flow = mode_flow_v3("careful")
        flow["steps"] = [step for step in flow["steps"] if step["id"] != "floor-guard"]
        ticket_steps(flow).remove("floor-guard")
        step_of(flow, "footprint")["needs"] = ["ticket-gate"]
        self.stops(flow, "floor-guard")

    def test_an_unsafe_flow_cannot_run(self):
        flow = mode_flow_v3("careful")
        flow["unsafe"] = "skip the review"
        self.stops(flow, "Block Flow marked unsafe cannot run: skip the review")

    def test_a_flow_of_another_mode_is_refused(self):
        self.stops(mode_flow_v3("fix"), "Block Flow must match the approved mode")

    def test_the_tester_after_an_existing_ticket_is_admitted(self):
        flow = mode_flow_v3("careful")
        step_of(flow, "tester")["inputs"]["after_ticket"] = "01"
        self.admits(flow)

    def test_the_tester_after_an_unknown_ticket_is_refused(self):
        flow = mode_flow_v3("careful")
        step_of(flow, "tester")["inputs"]["after_ticket"] = "09"
        self.stops(flow, "Block Flow step tester names unknown ticket 09")

    def test_version_one_still_takes_its_old_path(self):
        self.admits(mode_flow("careful"))
        self.assertEqual(read_progress(self.repo.state())["version"], 1)

    def test_version_one_template_must_stay_intact(self):
        flow = mode_flow("careful")
        step_of(flow, "build")["reason"] += " Changed."
        self.stops(flow, "Block Flow must keep the built-in careful template intact")

    def test_version_two_still_takes_its_old_path(self):
        flow = mode_flow("careful")
        flow["version"] = 2
        self.admits(flow)
        self.assertEqual(read_progress(self.repo.state())["version"], 2)

    def test_version_two_template_must_stay_intact(self):
        flow = mode_flow("careful")
        flow["version"] = 2
        step_of(flow, "build")["reason"] += " Changed."
        self.stops(flow, "Block Flow must keep the built-in careful template intact")


class LintVersionThree(unittest.TestCase):
    def warnings(self, flow):
        with tempfile.TemporaryDirectory() as folder:
            with open(os.path.join(folder, "flow.json"), "w", encoding="utf-8") as f:
                json.dump(flow, f)
            return lint.flow_problems(folder)

    @unittest.skipUnless(importlib.util.find_spec("jsonschema"), "requires the optional blocks extra")
    def test_a_looser_or_scope_flow_prints_its_class(self):
        errors, warnings = self.warnings(gate_later())
        self.assertEqual(errors, [])
        self.assertTrue(any("looser" in text and "careful" in text for text in warnings), warnings)
        flow = mode_flow_v3("careful")
        step_of(flow, "tester")["inputs"]["after_ticket"] = "01"
        errors, warnings = self.warnings(flow)
        self.assertTrue(any("scope" in text for text in warnings), warnings)

    @unittest.skipUnless(importlib.util.find_spec("jsonschema"), "requires the optional blocks extra")
    def test_the_template_and_a_stricter_flow_print_nothing(self):
        for flow in (mode_flow_v3("careful"), scouted()):
            self.assertEqual(self.warnings(flow), ([], []))


if __name__ == "__main__":
    unittest.main()
