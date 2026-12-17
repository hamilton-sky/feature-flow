"""A root `run_check` that names no ticket: admitted at a boundary, run for each ticket and once after the tickets."""

import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

from helpers import ROOT, Repo

sys.path.insert(0, str(ROOT))

from feature_flow.infra.block_evidence import read_progress
from feature_flow.plan.block_modes import mode_flow

FLOW = "plans/f/flow.json"
COMMANDS = "plans/f/commands.md"
MARKS = ".feature-flow/state/ran"
VERIFY = (
    "import sys\n"
    "from pathlib import Path\n"
    "state = Path('.feature-flow/state')\n"
    "if state.is_dir():\n"
    "    with (state / 'ran').open('a') as history:\n"
    "        print(sys.argv[1], file=history)\n"
    "print('stdout from ' + sys.argv[1])\n"
)
GATE = "import sys\nsys.exit(0)\n"


def root_check(name, at, check_id="compat", **inputs):
    return {"id": name, "type": "run_check", "version": 1, "at": at,
            "inputs": dict(check_id=check_id, **inputs), "reason": "Verify the behaviour at the boundary."}


@unittest.skipUnless(importlib.util.find_spec("jsonschema"), "requires the optional blocks extra")
class RootCheck(unittest.TestCase):
    def setUp(self):
        self.repo = Repo(tickets=(("01-a", "A", "—"), ("02-b", "B", "01")))
        self.addCleanup(self.repo.close)
        self.token = None
        py = sys.executable
        self.repo.path(COMMANDS).write_text(
            "# Commands\n\nMode: fix\nBuild: `\"%s\" -c pass`\nTest: `\"%s\" gate_test.py`\n"
            "Block check compat: `\"%s\" verify_feature.py compat`\n" % (py, py, py), encoding="utf-8")
        self.repo.path("verify_feature.py").write_text(VERIFY, encoding="utf-8")
        self.repo.path("gate_test.py").write_text(GATE, encoding="utf-8")
        self.repo.commit("approve the commands")

    def write_flow(self, *steps):
        flow = mode_flow("fix")
        flow["version"] = 2
        indexed = {step["id"]: step for step in flow["steps"]}
        for step in steps:
            if step.get("at") == "after_tickets":
                indexed["build-approved"]["inputs"]["then"].append(step["id"])
            elif "at" in step:
                indexed["tickets"]["inputs"]["steps"].append(step["id"])
            flow["steps"].append(step)
        self.repo.path(FLOW).write_text(json.dumps(flow, indent=2) + "\n", encoding="utf-8")
        self.repo.commit("plan(f): approve flow")

    def start(self, *steps, want=0):
        self.write_flow(*steps)
        code, out = self.repo.flow("start")
        self.assertEqual(code, want, out)
        if not want:
            self.token = out.split()[1]
        return out

    def flow(self, *args):
        code, out = self.repo.flow(*args, FLOW_SESSION=self.token)
        self.assertEqual(code, 0, out)
        return out

    def pass_reviews(self, out):
        with tempfile.TemporaryDirectory() as tmp:
            reply = Path(tmp) / "reply.md"
            reply.write_text("REVIEW: PASS\n", encoding="utf-8")
            while out.startswith("REVIEW"):
                self.flow("verdict", str(reply))
                out = self.flow("next")
        return out

    def marks(self):
        path = self.repo.path(MARKS)
        return path.read_text(encoding="utf-8").splitlines() if path.exists() else []

    def drive(self):
        out = self.flow("next")
        for name in ("01-a", "02-b"):
            self.assertTrue(out.startswith("BUILD "), out)
            self.repo.resolve("plans/f/tasks/%s.md" % name)
            out = self.pass_reviews(self.flow("next"))
        return out

    def test_a_root_check_without_a_ticket_is_admitted(self):
        self.start(root_check("each", "after_build"), root_check("last", "after_tickets"))

    def test_an_unregistered_check_is_refused(self):
        out = self.start(root_check("each", "after_build", "nope"), want=1)
        self.assertIn("nope is not registered", out)

    def test_extra_inputs_are_refused(self):
        out = self.start(root_check("each", "after_build", extra="x"), want=1)
        self.assertIn("Additional properties are not allowed ('extra' was unexpected)", out)

    def test_the_check_runs_for_each_ticket_at_its_boundary_and_once_after_the_tickets(self):
        self.start(root_check("each", "after_build"), root_check("last", "after_tickets"))
        out = self.drive()
        self.assertTrue(out.startswith("DONE"), out)
        self.assertEqual(self.marks(), ["compat"] * 4)
        rows = read_progress(self.repo.state())["checks"]
        self.assertEqual({row["id"]: len(row["attempts"]) for row in rows},
                         {"each@01": 2, "each@02": 1, "last": 1})
        self.assertTrue(all(row["attempts"][-1]["head"] == self.repo.head() for row in rows))
        self.assertEqual(sorted((row["id"], row["boundary"], row["status"]) for row in rows),
                         [("each@01", "ticket", "passed"), ("each@02", "ticket", "passed"),
                          ("last", "feature", "passed")])


if __name__ == "__main__":
    unittest.main()
