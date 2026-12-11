"""A mode's template, written out as plans/f/flow.json, runs the same session as the mode without the file.

Each scenario is played twice in fresh repos through the CLI (the harness is test_golden's Session): once with no
flow.json, once with flow.json = mode_flow_v3(<mode>) committed with the plan. Both set the same `Mode:` line and
FLOW_TRUSTED=1. The two recordings must match in the calls (command, exit code, stdout) and in the log events once
the BLOCK-STEP lines, which only an approved flow writes, are removed.
"""

import json
import unittest
from importlib.util import find_spec

from test_golden import ACCEPT, KEYS_MARK, LOG_MARK, PASS, PASSES_WHEN_BUILT, PYTHON, SPEC, Session, compare

T1, T2 = "plans/f/tasks/01-a.md", "plans/f/tasks/02-b.md"
FEATURE_FAIL = "FEATURE\n1. major x.py (ticket 01): wrong - fix it\n\nREVIEW: FAIL\n"


def one(s):
    s.start()
    s.call("next")
    s.call("prompt")
    s.build(T1)
    s.call("next")
    s.verdict(PASS)
    s.call("next")


def small(s):
    s.start(FLOW_FAST="1")
    s.call("next")
    s.build(T1)
    s.call("next")
    s.build(T2)
    s.call("next")
    s.scouts()
    s.call("prompt")
    s.verdict(PASS)
    s.call("next")


def feature(s):
    s.start()
    s.call("next")
    s.call("prompt")
    s.write(ACCEPT, PASSES_WHEN_BUILT)
    s.repo.commit("test(f): acceptance tests")
    s.call("next")
    s.build(T1, {"feature.txt": "done\n"})
    s.call("next")
    s.build(T2)
    s.call("next")
    s.call("prompt")
    s.verdict(FEATURE_FAIL)
    s.call("next")
    s.call("prompt")
    s.build("plans/f/tasks/03-feature-review-fixes-1.md")
    s.call("next")
    s.call("prompt")
    s.verdict(PASS)
    s.call("next")


def careful(s):
    s.start(FLOW_LANES="2")
    s.call("next")
    s.call("next")
    s.call("next")
    s.scouts("1")
    s.call("prompt", "1")
    s.build(T2, {"b/y.txt": "y\n"}, lane=2)
    s.call("next", "2")
    s.build(T1, {"a/x.txt": "x\n"}, lane=1)
    s.call("next", "1")
    s.call("prompt", "2")
    s.verdict(PASS, "2")
    s.call("next", "2")
    s.verdict(PASS, "1")
    s.call("next", "1")
    s.call("next")


ONE = (("01-a", "A", "—", ["Level: 2"]),)
TWO = ONE + (("02-b", "B", "01", ["Level: 2"]),)
LANES = (("01-a", "A", "—", ["Level: 2", "Touches: a/"]), ("02-b", "B", "—", ["Level: 2", "Touches: b/"]))
ACCEPTANCE = "Acceptance: `%s %s`\n" % (PYTHON, ACCEPT)
# mode: (scenario, plan, extra commands.md lines, spec, env)
SCENARIOS = {
    "fix": (one, ONE, "", None, {"FLOW_SCOUTS": "off"}),
    "explore": (one, ONE, "", None, {"FLOW_SCOUTS": "off"}),
    "small": (small, (("01-a", "A", "—", ["Level: 1"]), ("02-b", "B", "01", ["Level: 2"])), "", None,
              {"FLOW_TICKETS_PER_SESSION": "99"}),
    "feature": (feature, TWO, ACCEPTANCE, SPEC, {"FLOW_TICKETS_PER_SESSION": "99", "FLOW_SCOUTS": "off"}),
    "careful": (careful, LANES, "", None, {"FLOW_TICKETS_PER_SESSION": "99"}),
}


def recording(test, mode, flow):
    scenario, plan, commands, spec, env = SCENARIOS[mode]
    name = mode
    s = Session(test, plan, commands="Mode: %s\n%s" % (name, commands), spec=spec, **env)
    if flow:
        from feature_flow.plan.block_modes_v3 import mode_flow_v3
        s.write("plans/f/flow.json", json.dumps(mode_flow_v3(name), indent=2) + "\n")
        s.repo.commit("plan(f): approve flow")
    scenario(s)
    text = s.text()
    head, rest = text.split(LOG_MARK + "\n")
    log = rest.split(KEYS_MARK)[0]
    log = "".join(line + "\n" for line in log.splitlines() if ",BLOCK-STEP " not in line)
    return head + LOG_MARK + "\n" + log


@unittest.skipUnless(find_spec("jsonschema"), "requires the optional blocks extra")
class TemplateEquivalence(unittest.TestCase):
    def same(self, mode):
        plain = recording(self, mode, False)
        flowed = recording(self, mode, True)
        problem = compare("%s with flow.json" % mode, plain, flowed)
        if problem:
            self.fail(problem)

    def test_fix(self):
        self.same("fix")

    def test_explore(self):
        self.same("explore")

    def test_small(self):
        self.same("small")

    def test_feature(self):
        self.same("feature")

    def test_careful(self):
        self.same("careful")


if __name__ == "__main__":
    unittest.main()
