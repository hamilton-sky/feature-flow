"""Story 1: the build prompt carries the context."""

import unittest

import ctx_support as c

GUIDE = "# Guide build (fixture)"


class BuildPromptCarriesTheContext(unittest.TestCase):
    # - [ ] A version 3 `flow.json` whose `build` step has `inputs.context` of `"Use the retry helper in
    #       util/net.py."` is admitted at `start`.
    def test_a_flow_with_a_build_context_is_admitted_at_start(self):
        flow = c.with_contexts({"build": c.BUILD_TEXT})
        c.assert_valid(self, flow)
        s = c.session(self, flow, plan=c.ONE)
        rc, out = s.call("start")
        self.assertEqual(rc, 0, out)
        self.assertTrue(out.startswith("OK "), out)

    # - [ ] The BUILD prompt contains the heading `## Context from the flow for this step`, then a sentence saying
    #       it is the flow author's note and the guide's rules win, then the text, in that order, after the guide
    #       and before the task line (`Your task:`).
    def test_the_build_prompt_has_the_heading_the_sentence_and_the_text_in_order(self):
        s = c.started(self, c.with_contexts({"build": c.BUILD_TEXT}), plan=c.ONE)
        line = c.reach(s, "BUILD")
        self.assertTrue(line.startswith("BUILD %s " % c.T1), line)
        rc, prompt = s.call("prompt")
        self.assertEqual(rc, 0, prompt)
        c.assert_section(self, prompt, c.BUILD_TEXT)
        guide, heading = prompt.index(GUIDE), prompt.index(c.HEADING)
        text, task = prompt.index(c.BUILD_TEXT), prompt.index("Your task:")
        self.assertTrue(guide < heading < text < task, (guide, heading, text, task))

    # - [ ] With no context on the step, the BUILD prompt is byte-identical to the prompt of the same session
    #       without `flow.json`.
    # (a flow whose other steps carry a context, so the flow is only admitted once the field exists)
    def test_a_build_step_without_context_gives_the_prompt_of_a_session_without_flow_json(self):
        c.assert_same_without_context(self, "BUILD")

    # - [ ] The context shows in the prompt of every ticket the step builds, including a retry and a batch of
    #       tickets.
    def test_the_context_shows_in_every_ticket_and_in_a_retry(self):
        s = c.started(self, c.with_contexts({"build": c.BUILD_TEXT}), plan=c.TWO)
        line = c.reach(s, "BUILD %s" % c.T1)
        c.assert_section(self, s.call("prompt")[1], c.BUILD_TEXT)
        c.work(s, line)
        rc, out = s.call("next")
        self.assertTrue(c.first_line(out).startswith("REVIEW %s " % c.T1), out)
        s.verdict(c.FAIL * 2 if out.endswith(" pair") else c.FAIL)
        rc, out = s.call("next")
        self.assertTrue(out.startswith("BUILD %s " % c.T1), "the ticket is built again: %s" % out)
        c.assert_section(self, s.call("prompt")[1], c.BUILD_TEXT)
        c.work(s, c.first_line(out))
        line = c.reach(s, "BUILD %s" % c.T2)
        c.assert_section(self, s.call("prompt")[1], c.BUILD_TEXT)

    # (a lane build: the same prompt text, the same section; edge cases: "Lane (worktree) build")
    def test_a_lane_build_prompt_carries_the_context(self):
        plan = (("01-a", "A", "—", ["Level: 2", "Touches: a/"]), ("02-b", "B", "—", ["Level: 2", "Touches: b/"]))
        s = c.started(self, c.with_contexts({"build": c.BUILD_TEXT}), plan=plan, FLOW_LANES="2")
        lines = [s.call("next")[1] for _ in range(3)]  # one lane per call
        self.assertTrue(lines[0].startswith("BUILD %s 01" % c.T1), lines)
        self.assertTrue(lines[1].startswith("BUILD %s 02" % c.T2), lines)
        for lane in ("1", "2"):
            rc, prompt = s.call("prompt", lane)
            self.assertEqual(rc, 0, prompt)
            c.assert_section(self, prompt, c.BUILD_TEXT)


if __name__ == "__main__":
    unittest.main()
