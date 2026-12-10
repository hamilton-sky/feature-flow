"""`plan-steps`: the pre-plan blocks come from the mode's version 3 template, never from a feature's flow.json."""

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import helpers
from helpers import ROOT

sys.path.insert(0, str(ROOT))
from feature_flow import cli
from feature_flow.conductor import interpreter
from feature_flow.conductor.handlers import HANDLERS
from feature_flow.conductor.plan_steps import plan_steps
from feature_flow.plan.block_modes_v3 import mode_flow_v3
from feature_flow.plan.block_program import compile_program

EXPECTED = {
    "careful": ["STEP brainstorm brainstorm", "STEP plan-scouts scout", "STEP plan agent", "STEP plan-review agent",
                "STEP plan-approval ask_human"],
    "feature": ["STEP brainstorm brainstorm offer", "STEP plan-scouts scout", "STEP plan agent",
                "STEP plan-review agent", "STEP plan-approval ask_human"],
    "small": ["STEP plan-scouts scout", "STEP plan agent", "STEP plan-approval ask_human"],
    "fix": ["STEP diagnose agent", "STEP diagnosis-approval ask_human"],
    "explore": ["STEP setup ask_human", "STEP explore brainstorm", "STEP go-no-go ask_human",
                "STEP feature-on-go when", "STEP careful-on-go when"],
}


class Cli(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        env = {k: v for k, v in os.environ.items() if not k.startswith("FLOW_")}
        env["FLOW_DIR"] = str(self.root / "plans")
        patch = mock.patch.dict(os.environ, env, clear=True)
        patch.start()
        self.addCleanup(patch.stop)

    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(["f", "plan-steps", *args])
        return code, out.getvalue().splitlines(), err.getvalue()

    def commands(self, text):
        folder = self.root / "plans" / "f"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "commands.md").write_text(text, encoding="utf-8")


class PlanSteps(Cli):
    def test_each_mode_prints_the_template_pre_plan_in_order(self):
        for mode, lines in EXPECTED.items():
            with self.subTest(mode=mode):
                self.assertEqual(plan_steps(mode), lines)
                with mock.patch.dict(os.environ, {"FLOW_MODE": mode}):
                    self.assertEqual(self.run_cli(), (0, lines, ""))

    def test_careful_starts_with_a_required_brainstorm_and_small_has_none(self):
        self.assertEqual(plan_steps("careful")[0], "STEP brainstorm brainstorm")
        self.assertTrue(plan_steps("careful")[0].startswith("STEP brainstorm"))
        for mode in ("small", "fix"):
            self.assertFalse([line for line in plan_steps(mode) if " brainstorm" in line])

    def test_offer_is_only_on_the_feature_brainstorm(self):
        offers = [mode for mode in EXPECTED if any(line.endswith(" offer") for line in plan_steps(mode))]
        self.assertEqual(offers, ["feature"])

    def test_the_mode_comes_from_the_environment_the_brief_commands_md_then_feature(self):
        self.assertEqual(self.run_cli()[1], EXPECTED["feature"])
        self.commands("Mode: `small`\n")
        self.assertEqual(self.run_cli()[1], EXPECTED["small"])
        brief = self.root / "brief.md"
        brief.write_text("# Brief\n\nMode: careful\n", encoding="utf-8")
        self.assertEqual(self.run_cli(str(brief))[1], EXPECTED["careful"])
        with mock.patch.dict(os.environ, {"FLOW_MODE": "fix"}):
            self.assertEqual(self.run_cli(str(brief))[1], EXPECTED["fix"])

    def test_a_brief_without_a_mode_line_falls_back(self):
        brief = self.root / "brief.md"
        brief.write_text("# Brief\n\nMode: <the chosen or suggested build mode>\n", encoding="utf-8")
        self.assertEqual(self.run_cli(str(brief))[1], EXPECTED["feature"])

    def test_a_flow_json_does_not_change_the_output(self):
        self.commands("Mode: careful\n")
        before = self.run_cli()
        flow = mode_flow_v3("careful")
        flow["steps"] = [s for s in flow["steps"] if s["id"] != "brainstorm"]
        (self.root / "plans" / "f" / "flow.json").write_text(json.dumps(flow), encoding="utf-8")
        self.assertEqual(self.run_cli(), before)
        self.assertEqual(before[1], EXPECTED["careful"])

    def test_an_unknown_mode_is_a_usage_error(self):
        with mock.patch.dict(os.environ, {"FLOW_MODE": "bogus"}):
            code, out, err = self.run_cli()
        self.assertEqual((code, out), (2, []))
        self.assertIn("bogus", err)
        self.commands("Mode: nonsense\n")
        self.assertEqual(self.run_cli()[0], 2)
        with self.assertRaises(ValueError):
            plan_steps("nonsense")

    def test_a_missing_brief_is_a_usage_error(self):
        code, out, err = self.run_cli(str(self.root / "missing.md"))
        self.assertEqual((code, out), (2, []))
        self.assertIn("missing.md", err)

    def test_it_runs_untrusted_and_takes_no_extra_arguments(self):
        self.assertEqual(self.run_cli()[0], 0)
        self.assertNotIn("plan-steps", cli.RUNNER_ONLY)
        self.assertEqual(self.run_cli("a", "b")[0], 2)


class Handlers(unittest.TestCase):
    def test_every_pre_plan_type_of_every_mode_has_a_handler_that_names_its_command(self):
        for mode in EXPECTED:
            for step in compile_program(mode_flow_v3(mode)).pre_plan:
                with self.subTest(mode=mode, step=step["id"]):
                    ctx = {}
                    self.assertIsNone(HANDLERS[("pre_plan", step["type"])](object(), step, ctx))

    def test_the_commands_named(self):
        named = {}
        for step in compile_program(mode_flow_v3("careful")).pre_plan:
            ctx = {}
            HANDLERS[("pre_plan", step["type"])](object(), step, ctx)
            named[step["id"]] = ctx.get("command")
        self.assertEqual(named, {"brainstorm": "brainstorm-prompt", "plan-scouts": "plan-scouts",
                                 "plan": "plan-prompt", "plan-review": "plan-review-prompt",
                                 "plan-approval": "plan-accept"})

    def test_the_walk_passes_through_every_mode(self):
        for mode in EXPECTED:
            with self.subTest(mode=mode):
                c = mock.Mock()
                c.settings.mode = mode
                with mock.patch.object(interpreter, "active", return_value=None):
                    self.assertIsNone(interpreter.walk(c, "pre_plan", {}))


if __name__ == "__main__":
    unittest.main()
