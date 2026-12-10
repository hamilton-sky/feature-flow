import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import helpers

sys.path.insert(0, str(helpers.ROOT))
from feature_flow.plan import block_catalog, status

try:
    import jsonschema  # noqa: F401
    HAS_JSONSCHEMA = True
except ImportError:  # pragma: no cover
    HAS_JSONSCHEMA = False
requires_blocks = unittest.skipUnless(HAS_JSONSCHEMA, "install the blocks extra (jsonschema)")


def careful_flow():
    run = subprocess.run([sys.executable, "-m", "feature_flow", "blocks", "mode", "careful"], cwd=str(helpers.ROOT),
                         capture_output=True, text=True, timeout=120)
    flow = json.loads(run.stdout)
    flow["version"] = 2
    return flow


def floor_skipping_flow():
    flow = careful_flow()
    flow["steps"] = [step for step in flow["steps"] if step["id"] != "floor-guard"]
    for step in flow["steps"]:
        if step["id"] == "tickets":
            step["inputs"]["steps"].remove("floor-guard")
        if step["id"] == "footprint":
            step["needs"] = ["ticket-gate"]
    return flow


class Out:
    def __init__(self):
        self.text = ""

    def write(self, text):
        self.text += text


class PlanFlowLint(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cwd = os.getcwd()
        os.chdir(self.tmp.name)
        self.plan = Path("plans/f")
        (self.plan / "tasks").mkdir(parents=True)
        (self.plan / "commands.md").write_text("# Commands: f\n\nTest: `python3 -c pass`\n", encoding="utf-8")
        (self.plan / "tasks" / "01-a.md").write_text(
            "# T\n\nType: task\nStatus: open\nBlocked by: —\nTest first: no\nLevel: 1\nCheck: none a fixture\n\n"
            "## Done when\n\n- x\n", encoding="utf-8")

    def tearDown(self):
        os.chdir(self.cwd)
        self.tmp.cleanup()

    def lint(self):
        out, err = Out(), Out()
        return status.run(["f", "--lint"], out, err), out.text

    def write_flow(self, flow):
        (self.plan / "flow.json").write_text(json.dumps(flow, indent=2) + "\n", encoding="utf-8")

    def test_without_flow_json_nothing_new_is_said(self):
        code, out = self.lint()
        self.assertEqual(code, 0, out)
        self.assertNotIn("flow.json", out)

    @requires_blocks
    def test_a_valid_version_2_flow_passes(self):
        self.write_flow(careful_flow())
        code, out = self.lint()
        self.assertEqual(code, 0, out)
        self.assertNotIn("flow.json", out)

    @requires_blocks
    def test_a_flow_that_skips_the_floor_fails(self):
        self.write_flow(floor_skipping_flow())
        code, out = self.lint()
        self.assertEqual(code, 1, out)
        named = [line for line in out.splitlines() if line.startswith("flow.json: ")]
        self.assertEqual(len(named), 1, out)
        self.assertIn("floor-guard", named[0])

    def test_malformed_json_fails(self):
        (self.plan / "flow.json").write_text("{not json", encoding="utf-8")
        code, out = self.lint()
        self.assertEqual(code, 1, out)
        self.assertIn("flow.json: ", out)

    def test_duplicate_keys_and_nan_are_refused(self):
        for text in ('{"flow": "a", "flow": "b"}', '{"version": NaN}'):
            (self.plan / "flow.json").write_text(text, encoding="utf-8")
            code, out = self.lint()
            self.assertEqual(code, 1, out)
            self.assertIn("flow.json: ", out)

    def test_without_jsonschema_it_warns(self):
        self.write_flow({"flow": "careful", "version": 2, "steps": []})
        with mock.patch.object(block_catalog, "validate_flow",
                               side_effect=block_catalog.BlockValidationUnavailable("x")):
            code, out = self.lint()
        self.assertEqual(code, 0, out)
        self.assertIn("warning: flow.json not validated: install feature-flow-cli[blocks]", out)

    @requires_blocks
    def test_plan_accept_refuses_a_draft_with_an_invalid_flow(self):
        repo = helpers.Repo(tickets=())
        self.addCleanup(repo.close)
        draft = repo.path(".feature-flow/state/draft/g")
        (draft / "tasks").mkdir(parents=True)
        (draft / "tasks" / "01-a.md").write_text(
            "# A\n\nType: task\nStatus: open\nBlocked by: —\nTest first: no\nLevel: 1\nCheck: none a fixture\n\n"
            "## Done when\n\n- x\n", encoding="utf-8")
        for name, text in (("spec.md", "# Spec\n"), ("map.md", "# Map: g\n"), ("learnings.md", "# Learnings: g\n"),
                           ("commands.md", "# Commands: g\n\nTest: `true`\n"),
                           ("flow.json", json.dumps(floor_skipping_flow()))):
            (draft / name).write_text(text, encoding="utf-8")
        env = {k: v for k, v in os.environ.items() if not k.startswith("FLOW_")}
        run = subprocess.run([sys.executable, "scripts/flow.py", "g", "plan-accept"], cwd=str(repo.dir), env=env,
                             capture_output=True, text=True, timeout=120)
        self.assertEqual(run.returncode, 1, run.stdout)
        self.assertTrue(run.stdout.startswith("STOP the draft fails the plan check"), run.stdout)
        self.assertIn("flow.json", run.stdout)
        self.assertFalse(repo.path("plans/g").exists())


if __name__ == "__main__":
    unittest.main()
