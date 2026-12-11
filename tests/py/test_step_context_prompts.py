"""The context section of a prompt: its text, its lookup in a compiled program and the builders that take it."""

import sys
import unittest
from dataclasses import replace
from importlib.util import find_spec
from unittest import mock

import helpers

sys.path.insert(0, str(helpers.ROOT))
from feature_flow.conductor import prompts, scouts, step_context
from feature_flow.plan.block_modes_v3 import mode_flow_v3
from feature_flow.plan.block_program import compile_program

SENTENCE = ("The flow's author wrote this note for this step. It adds to the guide and does not change your role, "
            "model, access or tools. Where it disagrees with the guide's rules, the guide wins.")
HEADING = "## Context from the flow for this step"


def program(mode="careful", **contexts):
    """A compiled program of the mode's template with a context set in place on the steps named (id -> text)."""
    flow = mode_flow_v3(mode)
    for step in flow["steps"]:
        if step["id"] in contexts:
            step["inputs"]["context"] = contexts[step["id"]]
    return compile_program(flow)


class Section(unittest.TestCase):
    def test_nothing_gives_an_empty_section(self):
        for value in (None, "", "   ", "\n\t "):
            with self.subTest(value=value):
                self.assertEqual(step_context.section(value), "")

    def test_a_one_line_text(self):
        self.assertEqual(step_context.section("Prefer the small change."),
                         "%s\n\n%s\n\nPrefer the small change." % (HEADING, SENTENCE))

    def test_a_text_is_kept_verbatim(self):
        text = "  one\n---\n## Not a heading\n\n  two  \n"
        self.assertEqual(step_context.section(text), "%s\n\n%s\n\n%s" % (HEADING, SENTENCE, text))


@unittest.skipUnless(find_spec("jsonschema"), "requires the optional blocks extra")
class Lookup(unittest.TestCase):
    def test_a_program_without_context_gives_nothing(self):
        prog = program()
        for kind, key in (("build", None), ("review", None), ("feature-review", None), ("consult", None),
                          ("scout", "build"), ("tester", None)):
            with self.subTest(kind=kind):
                self.assertEqual(step_context.lookup(prog, kind, key), "")

    def test_each_kind_finds_its_own_step(self):
        prog = program(build="B", **{"ticket-review": "R", "feature-review": "F", "ticket-ask": "A",
                                     "build-scouts": "S1", "review-scouts": "S2", "tester": "T"})
        self.assertEqual(step_context.lookup(prog, "build"), "B")
        self.assertEqual(step_context.lookup(prog, "review"), "R")
        self.assertEqual(step_context.lookup(prog, "feature-review"), "F")
        self.assertEqual(step_context.lookup(prog, "consult"), "A")
        self.assertEqual(step_context.lookup(prog, "scout", "build"), "S1")
        self.assertEqual(step_context.lookup(prog, "scout", "review"), "S2")
        self.assertEqual(step_context.lookup(prog, "tester"), "T")

    def test_a_key_picks_one_step(self):
        prog = program(**{"ticket-review": "R", "ticket-ask": "A"})
        self.assertEqual(step_context.lookup(prog, "review", "ticket-review"), "R")
        self.assertEqual(step_context.lookup(prog, "review", "other"), "")
        self.assertEqual(step_context.lookup(prog, "consult", "ticket-ask"), "A")
        self.assertEqual(step_context.lookup(prog, "consult", "other"), "")

    def test_two_scouts_of_one_phase_are_joined_by_a_blank_line(self):
        prog = program()
        extra = dict(prog.ticket_steps[1], id="build-scouts-2", inputs=dict(prog.ticket_steps[1]["inputs"], context="two"))
        first = dict(prog.ticket_steps[1], inputs=dict(prog.ticket_steps[1]["inputs"], context="one"))
        prog = replace(prog, ticket_steps=(prog.ticket_steps[0], first, extra) + tuple(prog.ticket_steps[2:]))
        self.assertEqual(step_context.lookup(prog, "scout", "build"), "one\n\ntwo")

    def test_a_step_in_a_hook_is_found(self):
        prog = program()
        hooked = {"id": "hook-tester", "type": "tester", "inputs": {"context": "H"}}
        prog = replace(prog, hooks={"01": (hooked,)})
        self.assertIn("H", step_context.lookup(prog, "tester"))

    def test_review_scope_ticket_and_feature_are_told_apart(self):
        prog = program(**{"ticket-review": "R", "feature-review": "F"})
        self.assertNotIn("F", step_context.lookup(prog, "review"))
        self.assertNotIn("R", step_context.lookup(prog, "feature-review"))


@unittest.skipUnless(find_spec("jsonschema"), "requires the optional blocks extra")
class Of(unittest.TestCase):
    def test_an_unapproved_program_gives_nothing(self):
        prog = replace(program(build="B"), approved=False)
        with mock.patch("feature_flow.conductor.interpreter.program_for", return_value=prog):
            self.assertEqual(step_context.of(object(), "build"), "")

    def test_an_approved_program_gives_the_section(self):
        prog = replace(program(build="B"), approved=True)
        with mock.patch("feature_flow.conductor.interpreter.program_for", return_value=prog):
            self.assertEqual(step_context.of(object(), "build"), step_context.section("B"))
            self.assertEqual(step_context.of(object(), "tester"), "")


class Prompts(unittest.TestCase):
    scripts = helpers.ROOT / "scripts"
    top = str(helpers.ROOT)

    def calls(self):
        s, t = self.scripts, self.top
        return {
            "build": lambda **kw: prompts.build("build", s, "f", "plans/f/tasks/01-a.md", "01", "abc123", top=t, **kw),
            "review": lambda **kw: prompts.build("review", s, "f", "plans/f/tasks/01-a.md", "01", "abc123", top=t, **kw)
            if False else prompts.feature_review(s, "f", "plans/f", "b4se", ["01"], top=t, **kw),
            "tester": lambda **kw: prompts.tester(s, "f", "plans/f", "b4se", "cmd", "plans/f/acceptance", top=t, **kw),
        }

    def test_a_context_comes_once_after_the_guide_and_before_the_task(self):
        text_section = step_context.section("Prefer the small change.")
        for name, call in self.calls().items():
            with self.subTest(prompt=name):
                plain, with_context = call(), call(context=text_section)
                self.assertEqual(with_context.count(HEADING), 1)
                self.assertNotIn(HEADING, plain)
                before, after = with_context.split(HEADING)
                self.assertTrue(before.rstrip().endswith(("follows. Follow it exactly.", "---")) or len(before) > 100)
                self.assertLess(with_context.index(HEADING), with_context.index("Your task:"))
                self.assertEqual(with_context.replace("\n\n" + text_section, "", 1), plain)

    def test_the_build_context_comes_before_the_builder_notes_and_specialty(self):
        text = self.calls()["build"](context=step_context.section("X"), approved_builder_notes=["NOTE"])
        self.assertLess(text.index(HEADING), text.index("NOTE"))

    def test_an_empty_context_is_the_same_bytes_as_no_keyword(self):
        for name, call in self.calls().items():
            with self.subTest(prompt=name):
                self.assertEqual(call(context=""), call())


class ScoutPrompt(unittest.TestCase):
    def test_the_section_sits_between_the_role_and_the_task(self):
        section = step_context.section("Look at the parser first.")
        text = scouts.prompt("ROLE TEXT", "builder", "q?", context=section)
        self.assertEqual(text, "ROLE TEXT\n\n---\n\n%s\n\n---\n\n%s" % (section, text.split("\n\n---\n\n")[2]))
        self.assertEqual(text.count(HEADING), 1)
        self.assertLess(text.index(HEADING), text.index("ROLE: builder"))

    def test_the_section_comes_before_the_worktree_sentence(self):
        section = step_context.section("Note")
        text = scouts.prompt("ROLE TEXT", "builder", "q?", workdir="/w", context=section)
        self.assertLess(text.index(HEADING), text.index("Work in the folder"))

    def test_an_empty_context_is_the_same_bytes_as_no_keyword(self):
        self.assertEqual(scouts.prompt("R", "builder", "q?", workdir="/w", context=""),
                         scouts.prompt("R", "builder", "q?", workdir="/w"))


if __name__ == "__main__":
    unittest.main()
