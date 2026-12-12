"""Story 3: a bad context is refused by `blocks validate`."""

import unittest

import ctx_support as c

OK_TEXT = "Use the retry helper in util/net.py."


def control(test):
    """The flow with a good context on the build step validates: what is refused below is refused for its own sake."""
    c.assert_valid(test, c.with_contexts({"build": OK_TEXT}), "a good context on the build step")


def refused_on_build(test, value, why):
    flow = c.with_contexts({"build": value})
    c.assert_refused(test, flow, "build", why)


class BadContextIsRefused(unittest.TestCase):
    # - [ ] `blocks validate` refuses a context longer than 2000 characters, ...
    # (edge cases: "Context of 2001 characters": refused, naming the step path)
    def test_a_context_over_2000_characters_is_refused_naming_the_step(self):
        c.assert_valid(self, c.with_contexts({"build": "x" * c.LIMIT}), "2000 characters are allowed")
        refused_on_build(self, "x" * (c.LIMIT + 1), "2001 characters")

    # - [ ] ..., a context that is not a string, ...
    # (edge cases: "`context: 5` or `null`": refused as not a string)
    def test_a_context_that_is_not_a_string_is_refused(self):
        control(self)
        for value in (5, None, True, ["a note"], {"text": "a note"}):
            with self.subTest(value=value):
                refused_on_build(self, value, repr(value))

    # - [ ] ..., an empty or whitespace-only context, ...
    # (edge cases: "Context only spaces or only a control character": refused)
    def test_an_empty_or_whitespace_only_context_is_refused(self):
        control(self)
        for value in ("", " ", "   ", "\n", "\t", " \n\t \n"):
            with self.subTest(value=value):
                refused_on_build(self, value, repr(value))

    # - [ ] ..., and a context with a control character other than newline and tab.
    def test_a_context_with_a_control_character_is_refused_but_newline_and_tab_are_not(self):
        c.assert_valid(self, c.with_contexts({"build": "Line one.\n\tIndented line two.\nLine three."}),
                       "newline and tab are plain text")
        for value in ("a\x00b", "\x1b[31mred", "bell\x07", "back\x08space"):
            with self.subTest(value=value):
                refused_on_build(self, value, repr(value))
        refused_on_build(self, "\x00", "only a control character")

    # (edge cases: "Context text holding `---` or a `## ` line": added verbatim; it is valid text)
    def test_text_holding_a_rule_or_a_heading_line_is_valid(self):
        text = "Before.\n---\n## Not a real heading\nAfter."
        c.assert_valid(self, c.with_contexts({"build": text}), "a rule and a heading line in the text")

    # - [ ] It refuses a context on a block that takes none (`gate`, `run_check`, `command`, `acceptance_run`,
    #       `when`, and the rest), ...
    # (edge cases: "Context on `plan` agent, `gate`, `run_check`": refused)
    def test_a_context_on_a_block_that_takes_none_is_refused(self):
        control(self)
        targets = {"ticket-gate": "gate", "base-gate": "gate", "floor-guard": "run_check", "smoke": "command",
                   "acceptance-run": "acceptance_run", "build-approved": "when", "tickets": "for_each_ticket",
                   "acceptance-fixes": "fix_tickets", "handoff": "handoff", "plan-repair": "plan_repair",
                   "brainstorm": "brainstorm", "plan-approval": "ask_human"}
        for ident, kind in targets.items():
            with self.subTest(step=ident, block=kind):
                flow = c.with_contexts({ident: OK_TEXT})
                self.assertEqual(c.step(flow, ident)["type"], kind)
                c.assert_refused(self, flow, ident, kind)

    # - [ ] ..., on an `agent` step whose role is not `ticket-builder`, ...
    def test_a_context_on_an_agent_step_that_is_not_the_builder_is_refused(self):
        control(self)
        for ident in ("plan", "plan-review"):
            with self.subTest(step=ident):
                flow = c.with_contexts({ident: OK_TEXT})
                c.assert_refused(self, flow, ident, "the %s agent" % ident)
        consult = c.named(c.scaffold("agent"), "ask-po", role="flow-po", access="read")
        plain = c.add_ticket_step(c.mode_flow_v3("careful"), consult, before="ticket-review")
        c.assert_valid(self, plain, "an appended read-only agent step without context")
        c.step(plain, "ask-po")["inputs"]["context"] = OK_TEXT
        c.assert_refused(self, plain, "ask-po", "an agent of the role flow-po")

    # - [ ] ... and on a `scout` step of phase `plan`.
    def test_a_context_on_a_plan_scout_is_refused_but_the_other_phases_take_one(self):
        for ident in ("build-scouts", "review-scouts"):
            c.assert_valid(self, c.with_contexts({ident: OK_TEXT}), ident)
        flow = c.with_contexts({"plan-scouts": OK_TEXT})
        self.assertEqual(c.step(flow, "plan-scouts")["inputs"]["phase"], "plan")
        c.assert_refused(self, flow, "plan-scouts", "a scout of phase plan")

    # the steps that take one: the ticket `review`, the feature `review`, `consult`, `scout` and `tester`
    def test_the_blocks_that_dispatch_an_agent_take_a_context(self):
        for ident in ("build", "ticket-review", "feature-review", "ticket-ask", "build-scouts", "review-scouts",
                      "tester"):
            with self.subTest(step=ident):
                c.assert_valid(self, c.with_contexts({ident: OK_TEXT}), ident)

    # - [ ] A version 1 or 2 flow with a `context` is refused as before (their schemas are unchanged).
    def test_a_version_1_or_2_flow_with_a_context_is_refused(self):
        control(self)
        for version in (1, 2):
            for ident in ("build", "ticket-review"):
                with self.subTest(version=version, step=ident):
                    flow = c.mode_flow_v2("careful")
                    flow["version"] = version
                    c.step(flow, ident)["inputs"]["context"] = OK_TEXT
                    c.assert_refused(self, flow, ident, "version %d" % version)


if __name__ == "__main__":
    unittest.main()
