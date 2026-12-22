"""The ordered step trace of every mode's program stays identical.

`python3 tests/py/test_mode_step_trace.py --record` rewrites tests/py/golden/mode_step_trace.txt.
"""

import sys
import unittest
from pathlib import Path

from helpers import ROOT

sys.path.insert(0, str(ROOT))
from skywrights.conductor import plan_steps
from skywrights.plan.mode_template import mode_flow
from skywrights.plan.mode_steps import mode_flow_v3
from skywrights.plan.step_program import compile_program
from skywrights.plan.modes import ORDER

GOLDEN = Path(__file__).resolve().parent / "golden" / "mode_step_trace.txt"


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
