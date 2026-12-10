"""Admit version 2 Block Flows through `start`, keep version 2 evidence, and take FLOW_AUTO."""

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

from feature_flow.infra.block_evidence import KEY, encode, read_progress
from feature_flow.plan.block_modes import mode_flow

FLOW = "plans/f/flow.json"
COMMANDS = "plans/f/commands.md"
TICKET = "plans/f/tasks/01-a.md"
DIGEST = "ab" * 32
EXAMPLE = [
    {"id": "auth-touch", "type": "when", "version": 2, "at": "after_review",
     "inputs": {"condition": {"touches": "src/auth/"}, "then": ["security-review"]},
     "reason": "Sign-in code gets a security review even at level 2."},
    {"id": "security-review", "type": "review", "version": 2,
     "inputs": {"reviewers": 1, "rounds": 2, "on_fail": "build", "scope": "ticket", "specialty": "security"},
     "reason": "Probe the sign-in change as a hostile caller."},
    {"id": "twice-failed", "type": "when", "version": 2, "at": "on_fail",
     "inputs": {"condition": {"failures": {"at_least": 2}}, "then": ["next-move"]},
     "reason": "Two failed rounds usually mean the plan, not the code."},
    {"id": "next-move", "type": "decide", "version": 2,
     "inputs": {"by": "flow-architect", "question": "This ticket failed twice. What next?",
                "options": [{"id": "rebuild", "label": "Build again with the findings", "then": ["build"]},
                            {"id": "consult", "label": "Ask the product owner first", "then": ["ask-po", "build"]},
                            {"id": "halt", "label": "Stop for the user", "then": ["stop"]}],
                "default": "halt", "max": 1},
     "reason": "A fresh architect reads the findings and picks the cheapest way on."},
    {"id": "ask-po", "type": "agent", "version": 1, "inputs": {"role": "flow-po", "access": "read"},
     "reason": "Ask the product owner whether the ticket's behaviour is what the spec means."},
]


def deep(value):
    return json.loads(json.dumps(value))


def flow_of(mode, *steps, **top):
    flow = mode_flow(mode)
    flow["version"] = 2
    flow.update(top)
    indexed = {step["id"]: step for step in flow["steps"]}
    for step in steps:
        step = deep(step)
        if step.get("at") == "after_tickets":
            indexed["build-approved"]["inputs"]["then"].append(step["id"])
        elif "at" in step:
            indexed["tickets"]["inputs"]["steps"].append(step["id"])
        flow["steps"].append(step)
    return flow


def step_of(flow, name):
    return next(step for step in flow["steps"] if step["id"] == name)


def routed_check(name, command="compat"):
    return {"id": name, "type": "run_check", "version": 1, "inputs": {"check_id": command}, "reason": "Check it."}


def trigger(name, at, *targets, kind="when"):
    inputs = {"condition": {"mode": "careful"}, "then": list(targets)}
    return {"id": name, "type": kind, "version": 2, "at": at, "inputs": inputs, "reason": "Route it."}


@unittest.skipUnless(importlib.util.find_spec("jsonschema"), "requires the optional blocks extra")
class AdmitVersionTwo(unittest.TestCase):
    def setUp(self):
        self.repo = Repo(tickets=(("01-a", "Check compatibility", "—"),))
        self.addCleanup(self.repo.close)
        self.trust = "new"
        self.environment = {}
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

    def env(self):
        env = {key: value for key, value in os.environ.items() if not key.startswith("FLOW_")}
        env.update(self.homes, FLOW_TRUST=self.trust)
        env.update(self.environment)
        return env

    def run_flow(self, *args, want=0):
        result = subprocess.run(
            [sys.executable, "-I", "scripts/flow-trust.py", "f", *args], cwd=self.repo.dir, env=self.env(),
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

    def progress(self):
        return read_progress(self.repo.state())

    def test_example_flow_is_admitted_with_version_two_evidence(self):
        self.write(flow_of("careful", *EXAMPLE))
        self.assertTrue(self.run_flow("start").startswith("OK "))
        data = self.progress()
        self.assertEqual((data["version"], data["mode"]), (2, "careful"))
        self.assertEqual((data["routes"], data["changes"], data["pending"], data["auto"]), ([], [], [], False))
        self.assertEqual(data["checks"], [])
        self.assertNotIn("BLOCK-AUTO", self.repo.log())

    def test_auto_is_recorded_once(self):
        self.write(flow_of("careful", *EXAMPLE))
        self.environment["FLOW_AUTO"] = "1"
        self.run_flow("start")
        self.assertIs(self.progress()["auto"], True)
        self.environment["FLOW_TAKEOVER"] = "1"
        self.run_flow("start")
        self.assertEqual(self.repo.log().count("BLOCK-AUTO"), 1)

    def test_a_resumed_run_records_auto_when_started_unattended(self):
        self.write(flow_of("careful", *EXAMPLE))
        self.run_flow("start")
        self.assertIs(self.progress()["auto"], False)
        self.environment.update(FLOW_TAKEOVER="1", FLOW_AUTO="1")
        self.run_flow("start")
        self.assertIs(self.progress()["auto"], True)
        self.assertEqual(self.repo.log().count("BLOCK-AUTO"), 1)

    def test_agent_driver_is_recorded_as_auto(self):
        self.write(flow_of("careful", *EXAMPLE))
        self.environment["FLOW_DRIVER"] = "agent"
        self.run_flow("start")
        self.assertIs(self.progress()["auto"], True)
        self.assertEqual(self.repo.log().count("BLOCK-AUTO"), 1)

    def test_no_flow_writes_nothing_new(self):
        self.environment["FLOW_AUTO"] = "1"
        self.run_flow("start")
        self.assertNotIn(KEY, self.repo.state())
        self.assertNotIn("BLOCK-AUTO", self.repo.log())

    def test_version_one_flow_keeps_version_one_evidence(self):
        self.environment["FLOW_AUTO"] = "1"
        self.write(mode_flow("careful"))
        self.run_flow("start")
        data = self.progress()
        self.assertEqual(data["version"], 1)
        self.assertFalse({"auto", "routes", "changes", "pending"} & set(data))
        self.assertNotIn("BLOCK-AUTO", self.repo.log())

    def test_unsafe_flow_cannot_run(self):
        self.stops(flow_of("careful", unsafe="skip the review"),
                   "Block Flow marked unsafe cannot run: skip the review")

    def test_template_must_stay_intact(self):
        flow = flow_of("careful", *EXAMPLE)
        step_of(flow, "build")["reason"] += " Changed."
        self.stops(flow, "Block Flow must keep the built-in careful template intact")

    def test_after_review_in_a_small_flow_stops(self):
        self.commands("small")
        step = trigger("late", "after_review", "stop")
        self.stops(flow_of("small", step),
                   "Block Flow step late hangs after review, which small mode defers to the feature review")

    def test_unregistered_specialty_stops(self):
        flow = flow_of("careful", *EXAMPLE)
        step_of(flow, "security-review")["inputs"]["specialty"] = "wizardry"
        self.stops(flow, "wizardry")

    def test_specialty_from_the_plan_registry_is_admitted(self):
        flow = flow_of("careful", *EXAMPLE)
        step_of(flow, "security-review")["inputs"]["specialty"] = "wizardry"
        self.repo.path("plans/f/specialties.json").write_text(json.dumps({"profiles": [
            {"role": "reviewer", "profile": "wizardry", "focus": ["Spells"]}]}), encoding="utf-8")
        self.write(flow)
        self.assertTrue(self.run_flow("start").startswith("OK "))

    def test_explore_flow_takes_no_extra_step(self):
        self.commands("explore")
        flow = flow_of("explore")
        flow["steps"].append(trigger("any", "before_build", "stop"))
        self.stops(flow, "unsupported Block Flow step any")

    def test_steps_that_may_not_hang_there_stop(self):
        for kind in ("decide", "ask_human"):
            options = [{"id": "a", "label": "A", "then": []}, {"id": "b", "label": "B", "then": ["stop"]}]
            step = {"id": "late", "type": kind, "version": 2, "at": "after_tickets", "reason": "Pick.",
                    "inputs": {"question": "Go?", "options": options, "default": "a"}}
            if kind == "decide":
                step["inputs"]["by"] = "flow-architect"
            self.stops(flow_of("careful", step), "unsupported Block Flow step late")
        root_agent = {"id": "late", "type": "agent", "version": 1, "at": "after_build",
                      "inputs": {"role": "flow-po", "access": "read"}, "reason": "Ask."}
        self.stops(flow_of("careful", root_agent), "unsupported Block Flow step late")

    def test_routed_steps_must_be_safe(self):
        for step in (
            {"id": "hop", "type": "agent", "version": 1, "inputs": {"role": "flow-skeptic", "access": "read"},
             "reason": "Ask."},
            routed_check("hop", "missing"),
            {"id": "hop", "type": "command", "version": 1, "inputs": {"shell": "true", "timeout_seconds": 60},
             "reason": "Run."},
        ):
            with self.subTest(step["type"], id=step["inputs"]):
                self.stops(flow_of("careful", trigger("gate", "after_build", "hop"), step),
                           "Block Flow check missing" if step["type"] == "run_check" else
                           "unsupported Block Flow step hop")

    def test_routed_check_and_consult_are_admitted(self):
        self.write(flow_of("careful", trigger("gate", "after_build", "hop", "ask-po"), routed_check("hop"),
                           EXAMPLE[4]))
        self.assertTrue(self.run_flow("start").startswith("OK "))

    def test_hand_edited_version_two_evidence_is_refused(self):
        self.write(flow_of("careful", *EXAMPLE))
        self.run_flow("start")
        good = self.progress()
        self.assertIsNotNone(read_progress({KEY: encode(good)}))

        def route(sequence):
            return {"sequence": sequence, "step": "twice-failed", "boundary": "on_fail", "ticket": "01",
                    "kind": "when", "selected": "then", "by": "script", "reason": "r",
                    "plan_revision": good["plan_revision"]}

        def change(sequence, digest=DIGEST):
            return {"sequence": sequence, "digest": digest, "class": "stricter", "outcome": "adopted",
                    "by": "script", "summary": "s", "old_revision": good["plan_revision"],
                    "new_revision": good["plan_revision"]}

        ok = dict(good, routes=[route(1)], changes=[change(2)])
        self.assertEqual(len(read_progress({KEY: encode(ok)})["routes"]), 1)
        for name, edit in (
            ("repeated sequence", {"routes": [route(1), route(1)]}),
            ("route shares a sequence with a change", {"routes": [route(1)], "changes": [change(1)]}),
            ("gap in the sequence", {"routes": [route(2)]}),
            ("bad digest", {"changes": [change(1, "xyz")]}),
            ("auto not a boolean", {"auto": "yes"}),
            ("routes not a list", {"routes": {}}),
            ("pending missing", {"pending": None}),
        ):
            with self.subTest(name), self.assertRaisesRegex(ValueError, "invalid Block Flow evidence"):
                read_progress({KEY: encode(dict(good, **edit))})
        missing = {key: value for key, value in good.items() if key != "routes"}
        with self.assertRaisesRegex(ValueError, "invalid Block Flow evidence"):
            read_progress({KEY: encode(missing)})

    def test_version_two_revision_may_add_nothing_when_it_carries_a_change(self):
        self.write(flow_of("careful", *EXAMPLE))
        self.run_flow("start")
        good = self.progress()
        new = "cd" * 20
        revision = {"sequence": 1, "old_revision": good["plan_revision"], "new_revision": new, "reason": "r",
                    "added": []}
        change = {"sequence": 2, "digest": DIGEST, "class": "stricter", "outcome": "adopted", "by": "script",
                  "summary": "s", "old_revision": good["plan_revision"], "new_revision": new}
        data = dict(good, plan_revision=new, revisions=[revision], changes=[change])
        with self.assertRaisesRegex(ValueError, "invalid Block Flow evidence"):
            read_progress({KEY: encode(data)})
        data["revisions"] = [dict(revision, change=DIGEST)]
        self.assertEqual(read_progress({KEY: encode(data)})["revisions"][0]["added"], [])
        data["version"] = 1
        with self.assertRaisesRegex(ValueError, "invalid Block Flow evidence"):
            read_progress({KEY: encode({k: v for k, v in data.items() if k not in ("auto", "routes", "changes", "pending")})})


if __name__ == "__main__":
    unittest.main()
