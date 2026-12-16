"""The run-level steps (tester, acceptance run, fix tickets, feature review) run from the program, in its order."""

import json
import re
import sys
import unittest
from importlib.util import find_spec

from helpers import ROOT

sys.path.insert(0, str(ROOT))
from feature_flow.plan.block_modes_v3 import mode_flow_v3
from test_golden import ACCEPT, PASS, PASSES_WHEN_BUILT, PYTHON, SPEC, Session

needs_jsonschema = unittest.skipUnless(find_spec("jsonschema"), "requires the optional blocks extra")
SHA = re.compile(r"\b[0-9a-f]{40}\b")
TWO = (("01-a", "A", "—", ["Level: 2"]), ("02-b", "B", "01", ["Level: 2"]))
ONE = TWO[:1]


def session(test, mode, flow=None, plan=TWO, acceptance=True):
    commands = "Mode: %s\n" % mode
    if acceptance:
        commands += "Acceptance: `%s %s`\n" % (PYTHON, ACCEPT)
    s = Session(test, plan, commands=commands, spec=SPEC, FLOW_TICKETS_PER_SESSION="99", FLOW_SCOUTS="off")
    if flow is not None:
        s.write("plans/f/flow.json", json.dumps(flow, indent=2) + "\n")
        s.repo.commit("plan(f): approve flow")
    test.assertTrue(s.start().startswith("OK "))
    return s


def play(s, done_from=1, until=None, limit=40):
    """Play `next` the way the skill does; return the first line of each answer."""
    lines = []
    for _ in range(limit):
        first = (s.call("next")[1].splitlines() or [""])[0]
        lines.append(SHA.sub("<sha>", first))
        kind = first.split()[0] if first.split() else ""
        if until and first.startswith(until):
            break
        if kind == "BUILD":
            rel, num = first.split()[1:3]
            files = {"work-%s.txt" % num: "work\n"}
            if int(num) >= done_from:
                files["feature.txt"] = "done\n"
            s.build(rel, files)
        elif kind == "REVIEW":
            s.verdict((PASS, PASS) if first.endswith(" pair") else PASS)
        elif kind == "TEST":
            s.write(ACCEPT, PASSES_WHEN_BUILT)
            s.repo.commit("test(f): acceptance tests")
        else:
            break
    return lines


def events(s):
    return [line.split(",", 2)[2] for line in s.repo.log().splitlines() if line.count(",") >= 2]


def kinds(lines):
    return [line.split()[0] if line.split() else "" for line in lines]


@needs_jsonschema
class RunSteps(unittest.TestCase):
    def test_a_flow_in_the_templates_order_prints_the_same_lines_as_no_flow(self):
        plain = play(session(self, "feature"), done_from=2)
        flowed = play(session(self, "feature", mode_flow_v3("feature")), done_from=2)
        self.assertEqual(plain, flowed)
        self.assertEqual(kinds(plain)[0], "TEST")
        self.assertTrue(plain[-1].startswith("DONE"), plain)

    def test_a_tester_after_ticket_01_comes_after_its_review_and_before_ticket_02(self):
        flow = mode_flow_v3("careful")
        next(s for s in flow["steps"] if s["id"] == "tester")["inputs"]["after_ticket"] = "01"
        s = session(self, "careful", flow)
        lines = play(s, done_from=2)
        self.assertEqual(kinds(lines)[:5], ["BUILD", "REVIEW", "TEST", "BUILD", "REVIEW"], lines)
        self.assertTrue(lines[0].startswith("BUILD plans/f/tasks/01-a.md 01"), lines)
        self.assertTrue(lines[3].startswith("BUILD plans/f/tasks/02-b.md 02"), lines)
        self.assertEqual(kinds(lines).count("TEST"), 1)
        self.assertEqual(sum(1 for e in events(s) if e == "BLOCK-STEP tester"), 1)

    def test_a_tester_after_the_last_ticket_may_see_its_tests_pass(self):
        flow = mode_flow_v3("careful")
        next(s for s in flow["steps"] if s["id"] == "tester")["inputs"]["after_ticket"] = "01"
        lines = play(session(self, "careful", flow, plan=ONE), done_from=1)
        self.assertEqual(kinds(lines)[:3], ["BUILD", "REVIEW", "TEST"], lines)
        self.assertTrue(lines[-1].startswith("DONE"), lines)

    def test_an_acceptance_run_moved_before_the_feature_review_runs_there(self):
        flow = mode_flow_v3("feature")
        steps = {step["id"]: step for step in flow["steps"]}
        steps["acceptance-run"]["needs"] = ["remainder-checkpoint"]
        steps["feature-review"]["needs"] = ["acceptance-run"]
        s = session(self, "feature", flow, plan=ONE)
        lines = play(s)
        self.assertTrue(lines[-1].startswith("DONE"), lines)
        log = events(s)
        names = [e for e in log if e.startswith(("BLOCK-STEP acceptance-run", "BLOCK-STEP feature-review", "ACCEPT-PASS",
                                                  "FEATURE-PASS"))]
        self.assertEqual(names[:2], ["BLOCK-STEP acceptance-run", "ACCEPT-PASS " + PYTHON + " " + ACCEPT], names)
        self.assertLess(log.index("BLOCK-STEP acceptance-run"), log.index("BLOCK-STEP feature-review"))
        self.assertLess(names.index("ACCEPT-PASS " + PYTHON + " " + ACCEPT), names.index("FEATURE-PASS"))

    def test_a_failing_acceptance_run_writes_the_fix_ticket_through_its_step(self):
        s = session(self, "small", mode_flow_v3("small"), plan=ONE)
        lines = play(s, done_from=99, until="BUILD plans/f/tasks/02-acceptance-fixes-1.md")
        self.assertTrue(lines[-1].startswith("BUILD plans/f/tasks/02-acceptance-fixes-1.md"), lines)
        self.assertTrue((s.dir / "plans/f/tasks/02-acceptance-fixes-1.md").is_file())
        log = events(s)
        fail = next(i for i, e in enumerate(log) if e.startswith("ACCEPT-FAIL"))
        self.assertLess(log.index("BLOCK-STEP acceptance-run"), fail)
        self.assertIn("BLOCK-STEP acceptance-fixes", log)

    def test_no_acceptance_command_means_no_tester_and_no_block_step_for_it(self):
        s = session(self, "careful", mode_flow_v3("careful"), plan=ONE, acceptance=False)
        lines = play(s)
        self.assertNotIn("TEST", kinds(lines))
        self.assertTrue(lines[-1].startswith("DONE"), lines)
        self.assertFalse([e for e in events(s) if e.startswith(("BLOCK-STEP tester", "BLOCK-STEP acceptance-run"))])


if __name__ == "__main__":
    unittest.main()
