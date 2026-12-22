"""One scripted session per mode (fix, explore, small, feature, careful) through scripts/flow.py, to DONE.

test_golden.Session plays them; lifecycle_scenarios.engine_mode records their transcripts as evidence."""


from test_golden import ACCEPT, PASS, PASSES_WHEN_BUILT, PYTHON, SPEC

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
    s.start(fast="1")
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
    s.start(lanes="2")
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
    "fix": (one, ONE, "", None, {"scouts": "off"}),
    "explore": (one, ONE, "", None, {"scouts": "off"}),
    "small": (small, (("01-a", "A", "—", ["Level: 1"]), ("02-b", "B", "01", ["Level: 2"])), "", None,
              {"tickets_per_session": "99"}),
    "feature": (feature, TWO, ACCEPTANCE, SPEC, {"tickets_per_session": "99", "scouts": "off"}),
    "careful": (careful, LANES, "", None, {"tickets_per_session": "99"}),
}


