"""The ASK, scout and TEST prompts carry the context of their step. Played as scripted sessions (test_golden's
Session) with an approved flow.json of a template whose steps carry a context set in place; a step without one,
and a session without flow.json, give today's prompt."""

import json
import sys
import unittest
from importlib.util import find_spec
from pathlib import Path

import helpers
from test_golden import ACCEPT, PASS, PASSES_WHEN_BUILT, PYTHON, SPEC, Session

sys.path.insert(0, str(helpers.ROOT))
from feature_flow.conductor import step_context
from feature_flow.plan.block_modes_v3 import mode_flow_v3

HEADING = step_context.HEADING
T1 = "plans/f/tasks/01-a.md"
ONE = (("01-a", "A", "—", ["Level: 2"]),)
ASK_NOTE, OWN_ASK, SCOUT_NOTE, TESTER = "ASK-NOTE weigh the cache", "OWN-ASK-NOTE", "SCOUT-NOTE look for it", "TESTER-NOTE"
QUESTION = "\n## Ask: architect\n\nShould it be a or b?\n"


def step_of(flow, ident):
    return next(s for s in flow["steps"] if s["id"] == ident)


def flow_of(extra=(), before=None, **contexts):
    """The careful template with contexts set in place and `extra` steps (copies of a template step) added to the
    ticket steps, each before the step `before` names."""
    flow = mode_flow_v3("careful")
    names = step_of(flow, "tickets")["inputs"]["steps"]
    for source, ident, inputs in extra:
        new = json.loads(json.dumps(step_of(flow, source)))
        new["id"] = ident
        new["inputs"].update(inputs)
        target = step_of(flow, before)
        new["needs"] = list(target.get("needs", []))
        target["needs"] = [ident]
        names.insert(names.index(before), ident)
        flow["steps"].append(new)
    for ident, text in contexts.items():
        step_of(flow, ident)["inputs"]["context"] = text
    return flow


def session(test, flow, accept=False, scouts=False):
    commands = "Mode: careful\n" + ("Acceptance: `%s %s`\n" % (PYTHON, ACCEPT) if accept else "")
    env = {"FLOW_TICKETS_PER_SESSION": "99"}
    if not scouts:
        env["FLOW_SCOUTS"] = "off"
    s = Session(test, ONE, commands=commands, spec=SPEC, **env)
    if flow is not None:
        s.write("plans/f/flow.json", json.dumps(flow, indent=2) + "\n")
        s.repo.commit("plan(f): approve flow")
    rc, out = s.call("start")
    test.assertEqual(rc, 0, out)
    return s


def line_of(s):
    return s.clean(s.call("next")[1]).splitlines()[0]


def reach(s, want):
    """Drive the session until `next` prints a line that starts with `want`; return it without acting on it."""
    for _ in range(30):
        line = line_of(s)
        if line.startswith(want):
            return line
        kind = line.split()[0]
        if kind == "BUILD":
            s.build(line.split()[1], {"work-01-a.txt": "work\n", "feature.txt": "done\n"})
        elif kind == "REVIEW":
            s.verdict((PASS, PASS) if line.endswith(" pair") else PASS)
        elif kind == "TEST":
            s.write(ACCEPT, PASSES_WHEN_BUILT)
            s.repo.commit("test(f): acceptance tests")
        elif kind == "ASK":
            s.verdict("## Answer\n\nKeep it.\n\nANSWER: GIVEN\n")
        else:
            s.test.fail("driving to %r the session printed %r" % (want, line))
    s.test.fail("never reached %r" % want)


def prompt(s):
    return s.clean(s.call("prompt")[1])


def scout_prompts(s):
    """The prompt of every scout the phase handed out last lists, with its reply written."""
    out = s.call("scouts")[1]
    found = []
    if out.startswith("SCOUT"):
        for line in out.splitlines():
            found.append(s.clean(s.call("scout-prompt", line.split()[1])[1]))
            Path(line.split(" ", 3)[3]).write_text("the scout found the code in src/\n", encoding="utf-8")
    return found


def asked(s):
    """A session at the ASK of the builder's own `ASK:` reply."""
    reach(s, "BUILD")
    s.append(T1, QUESTION)
    line = line_of(s)
    assert line.startswith("ASK architect"), line
    return s


def once(test, text, note):
    test.assertEqual(text.count(HEADING), 1, text[:800])
    test.assertEqual(text.count(note), 1, text[:800])
    test.assertLess(text.index(HEADING), text.index(note))


@unittest.skipUnless(find_spec("jsonschema"), "requires the optional blocks extra")
class AskPrompt(unittest.TestCase):
    def test_a_consult_steps_context_is_in_the_ask_it_hands_out_and_not_another_consults(self):
        flow = flow_of(extra=(("ticket-ask", "consult-before-review", {"role": "architect", "question": "Right?"}),),
                       before="ticket-review", **{"consult-before-review": ASK_NOTE, "ticket-ask": OWN_ASK})
        s = session(self, flow)
        line = reach(s, "ASK")
        self.assertTrue(line.startswith("ASK architect %s 01" % T1), line)
        text = prompt(s)
        once(self, text, ASK_NOTE)
        self.assertNotIn(OWN_ASK, text)
        self.assertLess(text.index(HEADING), text.index("Your question comes from"))

    def test_a_builders_own_ask_holds_the_ticket_ask_context(self):
        s = asked(session(self, flow_of(**{"ticket-ask": OWN_ASK})))
        text = prompt(s)
        once(self, text, OWN_ASK)
        self.assertIn("Should it be a or b?", text)

    def test_a_reactive_ask_never_takes_a_stale_consult_step_id(self):
        """A consult that escalated to the user was never answered, so its step id is still in the state."""
        flow = flow_of(extra=(("ticket-ask", "consult-before-review", {"role": "architect", "question": "Right?"}),),
                       before="ticket-review", **{"consult-before-review": ASK_NOTE, "ticket-ask": OWN_ASK})
        s = session(self, flow)
        reach(s, "BUILD")
        for _ in range(2):  # the same question twice, answered: the third goes to the user
            s.append(T1, QUESTION)
            self.assertTrue(line_of(s).startswith("ASK"))
            s.verdict("## Answer\n\nKeep it.\n\nANSWER: GIVEN\n")
            self.assertTrue(line_of(s).startswith("BUILD"))
        path = s.repo.path(".feature-flow/state/flow-f.state")
        # the stale id as save() would leave it: one ask_step record (a second, appended one is a damaged file)
        kept = [line for line in path.read_text(encoding="utf-8").splitlines() if not line.startswith("ask_step=")]
        path.write_text("\n".join(kept + ["ask_step=consult-before-review"]) + "\n", encoding="utf-8")
        s.append(T1, QUESTION)
        line = line_of(s)
        self.assertFalse(line.startswith("ASK"), line)
        self.assertNotIn("ask_step=consult-before-review", path.read_text(encoding="utf-8"))

    def test_an_ask_without_a_context_is_the_one_without_flow_json(self):
        want = prompt(asked(session(self, None)))
        got = prompt(asked(session(self, flow_of(build=OWN_ASK, tester=TESTER))))
        self.assertEqual(got, want)
        self.assertNotIn(HEADING, want)


@unittest.skipUnless(find_spec("jsonschema"), "requires the optional blocks extra")
class TesterPrompt(unittest.TestCase):
    def test_the_test_prompt_holds_the_tester_context(self):
        s = session(self, flow_of(tester=TESTER, build="BUILD-ONLY"), accept=True)
        line = reach(s, "TEST")
        self.assertTrue(line.startswith("TEST plans/f"), line)
        text = prompt(s)
        once(self, text, TESTER)
        self.assertNotIn("BUILD-ONLY", text)
        self.assertLess(text.index("Your task:"), text.index(HEADING))
        self.assertLess(text.index(HEADING), text.index("## Do and don't"))

    def test_the_test_prompt_after_a_ticket_holds_it_too(self):
        flow = flow_of(tester=TESTER)
        step_of(flow, "tester")["inputs"]["after_ticket"] = "01"
        s = session(self, flow, accept=True)
        line = reach(s, "TEST")
        self.assertTrue(line.startswith("TEST plans/f"), line)
        once(self, prompt(s), TESTER)

    def test_a_test_prompt_without_a_context_is_the_one_without_flow_json(self):
        plain = session(self, None, accept=True)
        reach(plain, "TEST")
        other = session(self, flow_of(build=OWN_ASK), accept=True)
        reach(other, "TEST")
        self.assertEqual(prompt(other), prompt(plain))


@unittest.skipUnless(find_spec("jsonschema"), "requires the optional blocks extra")
class ScoutPrompt(unittest.TestCase):
    def test_a_build_scout_holds_the_build_scouts_context(self):
        s = session(self, flow_of(**{"build-scouts": SCOUT_NOTE, "review-scouts": "REVIEW-SCOUT"}), scouts=True)
        reach(s, "BUILD")
        found = scout_prompts(s)
        self.assertTrue(found)
        for text in found:
            once(self, text, SCOUT_NOTE)
            self.assertNotIn("REVIEW-SCOUT", text)

    def test_a_review_scout_holds_the_review_scouts_context(self):
        s = session(self, flow_of(**{"review-scouts": SCOUT_NOTE, "build-scouts": "BUILD-SCOUT"}), scouts=True)
        reach(s, "REVIEW plans/f all")
        found = scout_prompts(s)
        self.assertTrue(found)
        for text in found:
            once(self, text, SCOUT_NOTE)
            self.assertNotIn("BUILD-SCOUT", text)

    def test_a_consult_scout_holds_the_consult_scouts_context(self):
        flow = flow_of(extra=(("build-scouts", "consult-scouts", {"phase": "consult", "limit": 1, "enabled": True}),),
                       before="ticket-ask", **{"consult-scouts": SCOUT_NOTE, "build-scouts": "BUILD-SCOUT"})
        s = asked(session(self, flow, scouts=True))
        found = scout_prompts(s)
        self.assertTrue(found)
        for text in found:
            once(self, text, SCOUT_NOTE)
            self.assertNotIn("BUILD-SCOUT", text)

    def test_two_build_scout_steps_give_both_texts_in_document_order(self):
        flow = flow_of(extra=(("build-scouts", "build-scouts-more", {"phase": "build", "limit": 1, "enabled": True}),),
                       before="build", **{"build-scouts": "FIRST NOTE", "build-scouts-more": "SECOND NOTE"})
        s = session(self, flow, scouts=True)
        reach(s, "BUILD")
        found = scout_prompts(s)
        self.assertTrue(found)
        for text in found:
            self.assertIn("FIRST NOTE\n\nSECOND NOTE", text)
            self.assertEqual(text.count(HEADING), 1)

    def test_a_plan_scout_prompt_never_holds_a_context(self):
        s = session(self, flow_of(**{"build-scouts": SCOUT_NOTE}), scouts=True)
        s.write("plans/f/brief.md", "Build a thing in src/ that reads files.\n")
        out = s.call("plan-scouts", "plans/f/brief.md")[1]
        if out.startswith("SCOUT"):
            self.assertNotIn(HEADING, s.call("plan-scout-prompt", "1")[1])

    def test_scout_prompts_without_a_context_are_the_ones_without_flow_json(self):
        def seen(flow):
            s = session(self, flow, scouts=True)
            reach(s, "BUILD")
            return scout_prompts(s)
        want = seen(None)
        self.assertTrue(want)
        self.assertEqual(seen(flow_of(tester=TESTER, **{"ticket-review": "R"})), want)


if __name__ == "__main__":
    unittest.main()
