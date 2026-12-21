"""The ordered step trace of every supported mode and example flow stays identical.

`python3 tests/py/test_block_step_trace.py --record` rewrites tests/py/golden/block_step_trace.txt.
"""

import json
import sys
import unittest
from copy import deepcopy
from pathlib import Path

from helpers import ROOT

sys.path.insert(0, str(ROOT))
from feature_flow.conductor import plan_steps
from feature_flow.plan.block_modes import mode_flow
from feature_flow.plan.block_modes_v3 import mode_flow_v3
from feature_flow.plan.block_program import compile_program
from feature_flow.plan.modes import ORDER

GOLDEN = Path(__file__).resolve().parent / "golden" / "block_step_trace.txt"
EXAMPLE = ROOT / "feature_flow" / "plan" / "block_data" / "v1" / "examples" / "export.flow.json"


def custom_flow():
    """A feature template with one added tester hook and one added run step, wired by `needs`."""
    flow = deepcopy(mode_flow_v3("feature"))
    flow["steps"].append({"id": "audit", "type": "consult", "version": 3, "reason": "custom",
                          "inputs": {"role": "architect", "from": "agent", "question": "Audit?"},
                          "needs": ["feature-review"]})
    return flow


def line(step):
    return "%s %s" % (step["id"], step["type"])


def program_lines(title, program):
    out = ["== %s" % title]
    for scope in ("pre_plan", "run_steps", "ticket_steps"):
        out.extend("%s: %s" % (scope, line(step)) for step in getattr(program, scope))
    for number in sorted(program.hooks):
        out.extend("hook %s: %s" % (number, line(step)) for step in program.hooks[number])
    return out


def trace():
    out = []
    for mode in ORDER:
        out += program_lines("v3 " + mode, compile_program(mode_flow_v3(mode)))
        out.append("plan-steps: " + " | ".join(plan_steps.plan_steps(mode)))
        out.append("== v1 %s" % mode)
        out.extend(line(step) for step in mode_flow(mode)["steps"])
    out += program_lines("v3 custom", compile_program(custom_flow()))
    out.append("== v1 example export")
    out.extend(line(step) for step in json.loads(EXAMPLE.read_text(encoding="utf-8"))["steps"])
    return "\n".join(out) + "\n"


class StepTrace(unittest.TestCase):
    def test_trace_matches_the_recording(self):
        self.assertEqual(GOLDEN.read_text(encoding="utf-8"), trace())


if __name__ == "__main__":
    if "--record" in sys.argv:
        sys.argv.remove("--record")
        GOLDEN.write_text(trace(), encoding="utf-8")
    else:
        unittest.main()
