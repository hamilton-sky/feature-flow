"""Story 2: the other agent prompts carry their context (reviews, consults, scouts and the tester)."""

import unittest

import ctx_support as c

NOTE = "Check the error path of every call."
ASK_NOTE = "The architect should weigh the cache first."
SCOUT_NOTE = "Look for the retry helper first."


def consult_before_review(ctx_text, **others):
    flow = c.with_contexts(others)
    new = c.named(c.scaffold("consult"), "consult-before-review", role="architect",
                  question="Is the module boundary of this ticket right?", context=ctx_text)
    return c.add_ticket_step(flow, new, before="ticket-review")


class OtherPromptsCarryTheirContext(unittest.TestCase):
    # - [ ] A `context` on `ticket-review` is in the REVIEW prompt of a ticket (spec and quality pass of a pair
    #       alike); ...
    def test_a_ticket_review_context_is_in_both_passes_of_a_pair(self):
        s = c.started(self, c.with_contexts({"ticket-review": NOTE}), plan=c.ONE)
        line = c.reach(s, "REVIEW %s" % c.T1)
        self.assertTrue(line.endswith(" pair"), line)
        rc, prompt = s.call("prompt")
        self.assertEqual(rc, 0, prompt)
        c.assert_section(self, prompt, NOTE, count=2)
        tasks = [i for i in range(len(prompt)) if prompt.startswith("Your task:", i)]
        heads = [i for i in range(len(prompt)) if prompt.startswith(c.HEADING, i)]
        self.assertEqual(len(tasks), 2, prompt)
        self.assertTrue(heads[0] < tasks[0] < heads[1] < tasks[1], (heads, tasks))

    # - [ ] ...; on `feature-review` it is in the feature review prompt; ...
    def test_a_feature_review_context_is_in_the_feature_review_prompt_only(self):
        flow = c.with_contexts({"feature-review": NOTE, "ticket-review": "TICKET-NOTE-ONLY"})
        s = c.started(self, flow, plan=c.ONE)
        c.reach(s, "REVIEW plans/f all")
        rc, prompt = s.call("prompt")
        self.assertEqual(rc, 0, prompt)
        c.assert_section(self, prompt, NOTE)
        self.assertNotIn("TICKET-NOTE-ONLY", prompt)

    # - [ ] A `context` on a `consult` step is in the ASK prompt that step hands out (a consult of the builder's own
    #       `ASK:` reply uses the `ticket-ask` step's context).
    def test_a_consult_steps_context_is_in_the_ask_prompt_it_hands_out(self):
        s = c.started(self, consult_before_review(ASK_NOTE, **{"ticket-ask": "BUILDER-ASK-NOTE"}), plan=c.ONE)
        line = c.reach(s, "ASK")
        self.assertTrue(line.startswith("ASK architect %s 01" % c.T1), line)
        rc, prompt = s.call("prompt")
        self.assertEqual(rc, 0, prompt)
        c.assert_section(self, prompt, ASK_NOTE)
        self.assertNotIn("BUILDER-ASK-NOTE", prompt)

    def test_the_ticket_ask_context_is_in_the_ask_prompt_of_a_builders_question(self):
        s = c.started(self, c.with_contexts({"ticket-ask": ASK_NOTE}), plan=c.ONE)
        c.reach(s, "BUILD")
        s.append(c.T1, "\n## Ask: architect\n\nShould it be a or b?\n")
        rc, out = s.call("next")
        self.assertTrue(out.startswith("ASK architect %s 01" % c.T1), out)
        rc, prompt = s.call("prompt")
        self.assertEqual(rc, 0, prompt)
        c.assert_section(self, prompt, ASK_NOTE)
        self.assertIn("Should it be a or b?", prompt)

    # - [ ] A `context` on a `scout` step is in the prompt of each scout of that step's phase (build, review or
    #       consult).
    def test_a_build_scout_context_is_in_each_build_scout_prompt(self):
        s = c.started(self, c.with_contexts({"build-scouts": SCOUT_NOTE}), plan=c.ONE, scouts=True)
        c.reach(s, "BUILD")
        prompts = c.scout_prompts(s)
        self.assertTrue(prompts, "no build scout was handed out")
        for prompt in prompts:
            c.assert_section(self, prompt, SCOUT_NOTE)

    def test_a_review_scout_context_is_in_each_review_scout_prompt(self):
        s = c.started(self, c.with_contexts({"review-scouts": SCOUT_NOTE, "build-scouts": "BUILD-SCOUT-NOTE"}),
                      plan=c.ONE, scouts=True)
        c.reach(s, "REVIEW plans/f all")
        prompts = c.scout_prompts(s)
        self.assertTrue(prompts, "no review scout was handed out")
        for prompt in prompts:
            c.assert_section(self, prompt, SCOUT_NOTE)
            self.assertNotIn("BUILD-SCOUT-NOTE", prompt)

    def test_a_consult_scout_context_is_in_each_consult_scout_prompt(self):
        flow = c.with_contexts({})
        new = c.named(c.scaffold("scout"), "consult-scouts", phase="consult", limit=1, enabled=True,
                      context=SCOUT_NOTE)
        flow = c.add_ticket_step(flow, new, before="ticket-ask")
        s = c.started(self, flow, plan=c.ONE, scouts=True)
        c.reach(s, "BUILD")
        s.append(c.T1, "\n## Ask: architect\n\nShould it be a or b?\n")
        rc, out = s.call("next")
        self.assertTrue(out.startswith("ASK architect"), out)
        prompts = c.scout_prompts(s)
        self.assertTrue(prompts, "no consult scout was handed out")
        for prompt in prompts:
            c.assert_section(self, prompt, SCOUT_NOTE)

    # (edge cases: "Two scouts steps of one phase": each scout of the phase gets the contexts of the steps of that
    #  phase, in document order, joined by a blank line)
    def test_two_scout_steps_of_one_phase_join_their_contexts_in_document_order(self):
        flow = c.with_contexts({"build-scouts": "FIRST NOTE"})
        new = c.named(c.scaffold("scout"), "build-scouts-more", phase="build", limit=1, enabled=True,
                      context="SECOND NOTE")
        flow = c.add_ticket_step(flow, new, before="build")
        s = c.started(self, flow, plan=c.ONE, scouts=True)
        c.reach(s, "BUILD")
        prompts = c.scout_prompts(s)
        self.assertTrue(prompts, "no build scout was handed out")
        for prompt in prompts:
            self.assertIn("FIRST NOTE\n\nSECOND NOTE", prompt)

    # - [ ] A `context` on the `tester` step is in the TEST prompt.
    def test_a_tester_context_is_in_the_test_prompt(self):
        s = c.started(self, c.with_contexts({"tester": NOTE}), plan=c.ONE, accept=True)
        line = c.reach(s, "TEST")
        self.assertTrue(line.startswith("TEST plans/f"), line)
        rc, prompt = s.call("prompt")
        self.assertEqual(rc, 0, prompt)
        c.assert_section(self, prompt, NOTE)
        self.assertLess(prompt.index("# Guide test (fixture)"), prompt.index(c.HEADING))
        self.assertLess(prompt.index(c.HEADING), prompt.index("Your task:"))

    # - [ ] Each of these prompts without context is byte-identical to today's.
    # (a flow that carries a context on the steps of the other kinds, so it is admitted only once the field exists)
    def test_review_prompts_without_context_are_byte_identical(self):
        c.assert_same_without_context(self, "REVIEW")

    def test_ask_prompts_without_context_are_byte_identical(self):
        c.assert_same_without_context(self, "ASK")

    def test_scout_prompts_without_context_are_byte_identical(self):
        c.assert_same_without_context(self, "SCOUT")

    def test_test_prompts_without_context_are_byte_identical(self):
        c.assert_same_without_context(self, "TEST")


if __name__ == "__main__":
    unittest.main()
