"""The BUILD and REVIEW prompts carry the context of their step: build, ticket review, an extra review, the feature
review. Played as scripted sessions (test_golden's Session) with an approved flow.json of a template whose steps
carry a context set in place; a step without one, and a session without flow.json, give today's prompt."""

import json
import sys
import unittest
from importlib.util import find_spec

import helpers
from test_golden import ACCEPT, PASS, PASSES_WHEN_BUILT, PYTHON, SPEC, Session

sys.path.insert(0, str(helpers.ROOT))
from feature_flow.conductor import step_context
from feature_flow.plan.block_modes_v3 import mode_flow_v3

HEADING = step_context.HEADING
T1, T2 = "plans/f/tasks/01-a.md", "plans/f/tasks/02-b.md"
ONE = (("01-a", "A", "—", ["Level: 2"]),)
TWO = ONE + (("02-b", "B", "01", ["Level: 2"]),)
LANES = (("01-a", "A", "—", ["Level: 2", "Touches: a/"]), ("02-b", "B", "—", ["Level: 2", "Touches: b/"]))
FAIL = "SPEC\n\n1. blocker work-01-a.txt: the work is wrong - write it again\n\nREVIEW: FAIL\n"
BUILD, REVIEW, FEATURE = "BUILD-NOTE use the retry helper", "REVIEW-NOTE read the diff twice", "FEATURE-NOTE all tickets"
EXTRA = "EXTRA-NOTE probe as a hostile caller"
SECURITY = {"id": "security-review", "type": "review", "version": 2,
            "inputs": {"reviewers": 1, "rounds": 2, "on_fail": "build", "scope": "ticket", "specialty": "security"},
            "reason": "Probe the sign-in change as a hostile caller."}
AUTH_TOUCH = {"id": "auth-touch", "type": "when", "version": 2, "at": "after_review",
              "inputs": {"condition": {"touches": "src/auth/"}, "then": ["security-review"]},
              "reason": "Sign-in code gets a security review even at level 2."}


def flow_of(mode="careful", extra=(), **contexts):
    flow = mode_flow_v3(mode)
    for step in extra:
        if "at" in step:
            next(s for s in flow["steps"] if s["id"] == "tickets")["inputs"]["steps"].append(step["id"])
        flow["steps"].append(json.loads(json.dumps(step)))
    for step in flow["steps"]:
        if step["id"] in contexts:
            step["inputs"]["context"] = contexts[step["id"]]
    return flow


def session(test, flow, plan=ONE, mode="careful", accept=False, **env):
    commands = "Mode: %s\n" % mode + ("Acceptance: `%s %s`\n" % (PYTHON, ACCEPT) if accept else "")
    s = Session(test, plan, commands=commands, spec=SPEC, **dict({"FLOW_SCOUTS": "off", "FLOW_TICKETS_PER_SESSION": "99"}, **env))
    if flow is not None:
        s.write("plans/f/flow.json", json.dumps(flow, indent=2) + "\n")
        s.repo.commit("plan(f): approve flow")
    rc, out = s.call("start")
    test.assertEqual(rc, 0, out)
    return s


def prompt_of(s, kind, *lane):
    """The line `next` printed and the prompt of it (`kind` is only for the reader)."""
    rc, out = s.call("next", *lane)
    return s.clean(out), s.clean(s.call("prompt", *lane)[1])


def order(test, text, note):
    test.assertEqual(text.count(HEADING), 1, text[:800])
    test.assertEqual(text.count(note), 1)
    test.assertLess(text.index(HEADING), text.index(note))
    test.assertLess(text.index("Your task:"), text.index(HEADING))
    test.assertLess(text.index(note), text.index("## Do and don't"))


@unittest.skipUnless(find_spec("jsonschema"), "requires the optional blocks extra")
class BuildPrompt(unittest.TestCase):
    def test_the_build_prompt_holds_the_context_after_the_task_and_guide(self):
        s = session(self, flow_of(build=BUILD))
        line, text = prompt_of(s, "BUILD")
        self.assertTrue(line.startswith("BUILD"), line)
        order(self, text, BUILD)
        self.assertLess(text.index("# Guide build"), text.index(HEADING))

    def test_a_retry_carries_the_context(self):
        s = session(self, flow_of(build=BUILD))
        s.call("next")
        s.build(T1)
        s.verdict((FAIL, FAIL) if s.call("next")[1].endswith(" pair") else FAIL)
        line, text = prompt_of(s, "BUILD")
        self.assertTrue(line.startswith("BUILD"), line)
        order(self, text, BUILD)

    def test_a_lane_build_prompt_carries_the_context(self):
        s = session(self, flow_of(build=BUILD), plan=LANES, FLOW_LANES="2")
        s.call("next")
        s.call("next")
        s.call("next")
        for lane in ("1", "2"):
            order(self, s.clean(s.call("prompt", lane)[1]), BUILD)

    def test_a_batch_prompt_holds_it_once(self):
        s = session(self, flow_of("small", build=BUILD), plan=(("01-a", "A", "—", ["Level: 1"]),
                                                               ("02-b", "B", "01", ["Level: 2"])),
                    mode="small", FLOW_FAST="1")
        line, text = prompt_of(s, "BUILD")
        self.assertTrue(line.startswith("BUILD"), line)
        self.assertEqual(text.count(HEADING), 1, text[:800])
        self.assertEqual(text.count(BUILD), 1)

    def test_without_a_context_the_prompt_is_the_one_without_flow_json(self):
        plain = prompt_of(session(self, None), "BUILD")[1]
        for flow in (flow_of(), flow_of(**{"ticket-review": REVIEW})):
            self.assertEqual(prompt_of(session(self, flow), "BUILD")[1], plain)
            self.assertNotIn(HEADING, plain)


@unittest.skipUnless(find_spec("jsonschema"), "requires the optional blocks extra")
class ReviewPrompt(unittest.TestCase):
    def reviewed(self, flow, **kwargs):
        s = session(self, flow, **kwargs)
        s.call("next")
        s.build(T1, {"work-01-a.txt": "work\n", "feature.txt": "done\n"})
        return s

    def test_the_review_prompt_holds_the_ticket_review_context_once_per_pass(self):
        s = self.reviewed(flow_of(**{"ticket-review": REVIEW, "feature-review": FEATURE, "build": BUILD}))
        line, text = prompt_of(s, "REVIEW")
        self.assertTrue(line.startswith("REVIEW"), line)
        self.assertEqual(text.count(REVIEW), 2 if line.endswith(" pair") else 1, line)
        self.assertEqual(text.count(HEADING), text.count(REVIEW))
        self.assertNotIn(FEATURE, text)
        self.assertNotIn(BUILD, text)

    def test_a_review_without_a_context_is_the_one_without_flow_json(self):
        plain = self.reviewed(None)
        want = prompt_of(plain, "REVIEW")  # the cleaned line and prompt: shas are masked
        got = prompt_of(self.reviewed(flow_of(build=BUILD, **{"feature-review": FEATURE})), "REVIEW")
        self.assertEqual(got, want)

    def test_an_extra_review_uses_its_own_context(self):
        from unittest.mock import patch
        from feature_flow.conductor import interpreter

        security = dict(SECURITY, inputs=dict(SECURITY["inputs"], context=EXTRA))
        flow = flow_of(extra=(AUTH_TOUCH, security), **{"ticket-review": REVIEW})
        with patch.object(interpreter, "_approved_v3", return_value=flow), patch.object(interpreter, "active"):
            text = step_context.of(None, "review", "security-review")
        self.assertEqual(text.count(EXTRA), 1)
        self.assertEqual(text.count(HEADING), 1)
        self.assertNotIn(REVIEW, text)

    def test_unimplemented_v3_conditional_reviews_stop_before_build(self):
        flow = flow_of(extra=(AUTH_TOUCH, SECURITY))
        s = Session(self, ONE, commands="Mode: careful\n", spec=SPEC)
        s.write("plans/f/flow.json", json.dumps(flow) + "\n")
        s.repo.commit("plan(f): unsupported route")
        rc, out = s.call("start")
        self.assertNotEqual(rc, 0)
        self.assertIn("unsupported Block Flow step auth-touch", out)


@unittest.skipUnless(find_spec("jsonschema"), "requires the optional blocks extra")
class FeatureReviewPrompt(unittest.TestCase):
    def final(self, flow):
        s = session(self, flow, accept=True)
        for _ in range(12):
            line, text = prompt_of(s, "")
            if line.startswith("REVIEW plans/f all"):
                return text
            if line.startswith("TEST"):
                s.write(ACCEPT, PASSES_WHEN_BUILT)
                s.repo.commit("test(f): acceptance tests")
            elif line.startswith("BUILD"):
                s.build(line.split()[1], {"work.txt": "w\n", "feature.txt": "done\n"})
            elif line.startswith("REVIEW"):
                s.verdict((PASS, PASS) if line.endswith(" pair") else PASS)
        self.fail("no feature review")

    def test_the_feature_review_prompt_holds_the_feature_review_context(self):
        text = self.final(flow_of(**{"feature-review": FEATURE, "ticket-review": REVIEW}))
        self.assertEqual(text.count(FEATURE), 1, text[:800])
        self.assertEqual(text.count(HEADING), 1)
        self.assertNotIn(REVIEW, text)

    def test_without_a_context_it_is_the_one_without_flow_json(self):
        plain = self.final(None)
        self.assertEqual(self.final(flow_of(build=BUILD, **{"ticket-review": REVIEW})), plain)
        self.assertNotIn(HEADING, plain)


if __name__ == "__main__":
    unittest.main()
