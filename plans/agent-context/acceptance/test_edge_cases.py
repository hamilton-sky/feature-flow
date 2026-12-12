"""The edge cases of the spec that no story file holds.

The other rows are tested where their story is: 2001 characters, `5` or `null`, a context on `plan`, `gate` or
`run_check`, and spaces or a control character (test_story_3_a_bad_context_is_refused.py); a context removed mid-run
and an appended `scout` (test_story_4_a_context_change_mid_run_needs_the_yes.py); two `scout` steps of one phase
(test_story_2_the_other_agent_prompts_carry_their_context.py); a lane build
(test_story_1_the_build_prompt_carries_the_context.py).
"""

import unittest

import ctx_support as c


class EdgeCases(unittest.TestCase):
    # | Context text holding `---` or a `## ` line | added verbatim; the heading above it says whose note it is |
    def test_text_with_a_rule_and_a_heading_line_is_added_verbatim(self):
        text = "Before the rule.\n---\n## Not a real heading\nAfter the heading.\n\n\tIndented."
        s = c.started(self, c.with_contexts({"build": text}), plan=c.ONE)
        c.reach(s, "BUILD")
        rc, prompt = s.call("prompt")
        self.assertEqual(rc, 0, prompt)
        self.assertEqual(prompt.count(c.HEADING), 1, prompt)
        self.assertIn(text, prompt)
        self.assertLess(prompt.index(c.HEADING), prompt.index(text))
        self.assertLess(prompt.index(text), prompt.index("Your task:"))

    # | Version 1 or 2 flow, or no `flow.json` | no context, prompts as today |
    def test_a_version_2_flow_with_a_context_is_not_admitted_and_one_without_runs_as_before(self):
        c.started(self, c.with_contexts({"build": c.BUILD_TEXT}), plan=c.ONE)  # version 3 takes it
        flow = c.mode_flow_v2("careful")
        c.step(flow, "build")["inputs"]["context"] = c.BUILD_TEXT
        s = c.session(self, flow, plan=c.ONE)
        rc, out = s.call("start")
        self.assertEqual(rc, 1, out)
        self.assertTrue(out.startswith("STOP"), out)
        self.assertIn("context", out)
        plain = c.session(self, c.mode_flow_v2("careful"), plan=c.ONE)
        rc, out = plain.call("start")
        self.assertEqual(rc, 0, out)
        c.reach(plain, "BUILD")
        self.assertNotIn(c.HEADING, plain.call("prompt")[1])

    def test_a_session_without_flow_json_prompts_carry_no_context_section(self):
        c.started(self, c.with_contexts({"build": c.BUILD_TEXT}), plan=c.ONE)  # the field exists
        s = c.session(self, None, accept=True, scouts=True)
        s.start()
        for kind, prompt in c.transcript(s):
            self.assertNotIn(c.HEADING, prompt, kind)


if __name__ == "__main__":
    unittest.main()
