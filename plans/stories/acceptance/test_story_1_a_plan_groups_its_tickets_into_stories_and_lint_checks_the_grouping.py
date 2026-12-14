"""Story 1: a plan groups its tickets into stories and `flow-status.py <feature> --lint` checks the grouping."""

import re
import sys
import unittest

from story_support import ROOT, PlanDir

sys.path.insert(0, str(ROOT))
from feature_flow.plan import tickets  # the package under test, from this checkout

BASE = "Smoke: `python3 -c pass`\nTest: `python3 -c pass`\n"


class Story1Lint(unittest.TestCase):
    def plan(self, numbers=(1, 2, 3), story="a", commands="Story a: light\n", extra=BASE, blocked=None):
        plan = PlanDir(self)
        plan.commands(extra + commands)
        paths = []
        for num in range(1, max(list(numbers) + [3]) + 1):
            header = ["Story: %s" % story] if num in numbers else []
            paths.append(plan.ticket(num, header, (blocked or {}).get(num)))
        self.paths = paths
        return plan

    def problem_lines(self, out, needle):
        return [line for line in out.splitlines() if needle in line]

    # A plan whose tickets carry `Story: a` (three tickets numbered one after another) and whose `commands.md`
    # has `Story a: light` passes `flow-status.py <feature> --lint` with exit 0 and no story message.
    def test_a_three_ticket_story_with_a_depth_passes_lint_and_is_read_by_the_graph(self):
        plan = self.plan()
        code, out = plan.lint()
        self.assertEqual(code, 0, out)
        self.assertNotIn("Story", out)
        graph = tickets.Graph([str(p) for p in self.paths])
        story = getattr(graph, "story", {})
        self.assertEqual({n: story.get(n) for n in (1, 2, 3)}, {1: "a", 2: "a", 3: "a"})

    # A ticket whose `Story:` name has no `Story <name>:` line in `commands.md` fails `--lint` (exit 1); the output
    # names the ticket number and the story.
    def test_a_story_with_no_depth_line_fails_lint_naming_the_ticket_and_the_story(self):
        code, out = self.plan(commands="").lint()
        self.assertEqual(code, 1, out)
        self.assertTrue(re.search(r"(?m)^0[123]\b.*Story a", out), out)

    # A depth other than `strict`, `light`, `lightest` or `none` fails `--lint`; the output names the story and
    # the value.
    def test_a_depth_that_is_not_one_of_the_four_fails_lint_naming_story_and_value(self):
        code, out = self.plan(commands="Story a: heavy\n").lint()
        self.assertEqual(code, 1, out)
        self.assertTrue([l for l in out.splitlines() if "Story a" in l and "heavy" in l], out)

    # A story with fewer than 3 or more than 5 tickets fails `--lint`; the output names the story and says `3 to 5`.
    def test_a_story_of_two_tickets_fails_lint_with_3_to_5(self):
        code, out = self.plan(numbers=(1, 2)).lint()
        self.assertEqual(code, 1, out)
        self.assertTrue([l for l in out.splitlines() if "Story a" in l and "3 to 5" in l], out)

    def test_a_story_of_six_tickets_fails_lint_with_3_to_5(self):
        code, out = self.plan(numbers=(1, 2, 3, 4, 5, 6)).lint()
        self.assertEqual(code, 1, out)
        self.assertTrue([l for l in out.splitlines() if "Story a" in l and "3 to 5" in l], out)

    # A `Story <name>:` line that no ticket uses fails `--lint`, naming the story.
    def test_a_depth_line_no_ticket_uses_fails_lint_naming_the_story(self):
        code, out = self.plan(commands="Story a: light\nStory ghost: none\n").lint()
        self.assertEqual(code, 1, out)
        self.assertTrue([l for l in out.splitlines() if "Story ghost" in l], out)

    # A story whose tickets are not numbered one after another ... fails `--lint`, naming the ticket.
    def test_a_story_with_a_gap_in_its_numbers_fails_lint_naming_a_ticket(self):
        plan = PlanDir(self)
        plan.commands(BASE + "Story a: light\n")
        plan.ticket(1, ["Story: a"])
        plan.ticket(2, ["Story: a"])
        plan.ticket(3, [])
        plan.ticket(4, ["Story: a"])
        code, out = plan.lint()
        self.assertEqual(code, 1, out)
        self.assertTrue(re.search(r"(?m)^0[1-4]\b.*Story a", out), out)

    # ... or a story ticket blocked by a ticket numbered after it, fails `--lint`, naming the ticket.
    def test_a_story_ticket_blocked_by_a_later_ticket_fails_lint_naming_it(self):
        plan = PlanDir(self)
        plan.commands(BASE + "Story a: light\n")
        plan.ticket(1, ["Story: a"])
        plan.ticket(2, ["Story: a"], blocked="04")
        plan.ticket(3, ["Story: a"])
        plan.ticket(4, [], blocked="—")
        code, out = plan.lint()
        self.assertEqual(code, 1, out)
        self.assertTrue(re.search(r"(?m)^02\b.*Story a", out), out)

    # A plan with stories and a `Gate:` line other than `Gate: off unsafe` ... fails `--lint`.
    def test_a_story_plan_with_another_gate_line_fails_lint(self):
        for gate in ("batch 3", "end", "each"):
            with self.subTest(gate=gate):
                code, out = self.plan(extra=BASE + "Gate: `%s`\n" % gate).lint()
                self.assertEqual(code, 1, out)
                self.assertIn("Gate", out)

    # A plan with stories and ... `Mode: careful` or `Mode: fix`, fails `--lint`.
    def test_a_story_plan_in_careful_or_fix_mode_fails_lint(self):
        for mode in ("careful", "fix"):
            with self.subTest(mode=mode):
                code, out = self.plan(extra=BASE + "Mode: `%s`\n" % mode).lint()
                self.assertEqual(code, 1, out)
                self.assertIn(mode, out)


if __name__ == "__main__":
    unittest.main()
