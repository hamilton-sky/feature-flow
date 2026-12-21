"""Regression cases for external gate inputs and route explanations."""

import json
import os
import shlex
import shutil
import unittest
from pathlib import Path

import test_gate_skip
from skywrights.infra import envvars
from skywrights.plan import routing


class DeliveryInputs(unittest.TestCase):
    def setUp(self):
        self.g = test_gate_skip.GateSkip()
        self.g.setUp()
        self.addCleanup(self.g.doCleanups)
        self.addCleanup(self.g.tearDown)

    def test_external_fixture_change_cannot_reuse_green(self):
        g = self.g
        fixture = g.counter.parent / "fixture"
        fixture.write_text("ok")
        envvars.put("gate_inputs", json.dumps([str(fixture)]))
        g.commands("assert open(%r).read()=='ok'" % str(fixture))
        g.repo.commit("use fixture")
        self.assertIsNone(g.full()[0])
        self.assertIsNone(g.full()[0])
        self.assertEqual(g.runs(), 1)
        fixture.write_text("changed")
        self.assertEqual(g.full()[0], "gate (full)")
        self.assertIn("GATE-RERUN inputs-changed", g.c.events)

    def test_unattended_unknown_inputs_never_reuse(self):
        os.environ["SKYWRIGHTS_UNATTENDED"] = "1"
        for setting in ("", "not-json", '["missing"]'):
            envvars.put("gate_inputs", setting)
            for _ in range(2):
                self.assertIsNone(self.g.full()[0])
        self.assertEqual(self.g.runs(), 6)
        self.assertIn("GATE-RERUN unverified-inputs", self.g.c.events)

    @unittest.skipIf(os.name == "nt", "POSIX executable")
    def test_replaced_tool_at_same_path_forces_gate(self):
        g = self.g
        tool = g.counter.parent / "verify"
        tool.write_text("#!/bin/sh\nexit 0\n")
        tool.chmod(0o755)
        os.environ["PATH"] = str(tool.parent) + os.pathsep + os.environ["PATH"]
        g.c.commands.write_text("Test: verify\n")
        g.repo.commit("use tool")
        self.assertIsNone(g.full()[0])
        tool.write_text("#!/bin/sh\nexit 1\n")
        self.assertEqual(g.full()[0], "gate (full)")

    @unittest.skipIf(os.name == "nt", "POSIX shell")
    def test_replaced_gate_shell_forces_gate(self):
        g = self.g
        bash = shutil.which("bash")
        shell = g.counter.parent / "bash"
        shell.write_text("#!/bin/sh\nexec %s \"$@\"\n" % shlex.quote(bash), encoding="utf-8")
        shell.chmod(0o755)
        os.environ["PATH"] = str(shell.parent) + os.pathsep + os.environ["PATH"]
        self.assertIsNone(g.full()[0])
        shell.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        self.assertEqual(g.full()[0], "gate (full)")
        self.assertIn("GATE-RERUN inputs-changed", g.c.events)

    def test_quick_promotion_explains_acceptance(self):
        config = Path(".skywrights/commands.md")
        config.parent.mkdir(exist_ok=True)
        config.write_text("Acceptance: verify\n")
        route, _, why = routing.choose("quick", {}, ["app.txt"], Path.cwd().resolve())
        self.assertEqual(route, "feature")
        self.assertIn("Acceptance", why)
