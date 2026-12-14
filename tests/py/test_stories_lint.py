import os
import sys
import tempfile
import unittest
from pathlib import Path

import helpers

sys.path.insert(0, str(helpers.ROOT))
from feature_flow.plan import status, stories, tickets

CHECKED = "\n```check\n$ true\n```\n"


class Out:
    def __init__(self):
        self.text = ""

    def write(self, text):
        self.text += text


class StoriesLintTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cwd = os.getcwd()
        os.chdir(self.tmp.name)
        self.plan = Path("plans/f")
        (self.plan / "tasks").mkdir(parents=True)
        self.extra = ""
        self.commands("")

    def tearDown(self):
        os.chdir(self.cwd)
        self.tmp.cleanup()

    def commands(self, text):
        self.extra += text
        (self.plan / "commands.md").write_text("# Commands: f\n\nTest: `python3 -c pass`\n" + self.extra,
                                               encoding="utf-8")

    def ticket(self, num, story=None, blocked="—", status_word="open"):
        header = "Story: %s\n" % story if story else ""
        text = ("# T\n\nType: task\nStatus: %s\nBlocked by: %s\nTest first: no\nLevel: 2\n%s\nbody\n\n"
                "## Done when\n\n- x\n%s" % (status_word, blocked, header, CHECKED))
        (self.plan / "tasks" / ("%02d-t.md" % num)).write_text(text, encoding="utf-8")

    def graph(self):
        paths = sorted(p.as_posix() for p in (self.plan / "tasks").glob("*.md"))
        return tickets.Graph(paths), (self.plan / "commands.md").read_text(encoding="utf-8")

    def lint(self):
        out, err = Out(), Out()
        code = status.run(["f", "--lint"], out, err)
        return code, out.text

    def story(self, name="a", count=3, first=1, depth="light"):
        for i in range(count):
            self.ticket(first + i, name)
        if depth:
            self.commands("Story %s: %s\n" % (name, depth))

    def test_a_good_plan_passes(self):
        self.story()
        self.assertEqual(self.lint()[0], 0)
        g, text = self.graph()
        self.assertEqual(stories.problems(g, text), [])
        self.assertEqual(g.story, {1: "a", 2: "a", 3: "a"})

    def test_read_orders_stories_by_first_ticket(self):
        self.story("b", 3, 1, "none")
        for n in (4, 5, 6):
            self.ticket(n, "a")
        self.commands("Story b: none\nStory a: strict\n")
        g, text = self.graph()
        found = stories.read(g, text)
        self.assertEqual([(s.name, s.depth, s.numbers) for s in found],
                         [("b", "none", [1, 2, 3]), ("a", "strict", [4, 5, 6])])
        self.assertEqual(stories.DEPTHS, ("strict", "light", "lightest", "none"))

    def test_a_missing_depth_is_named_on_each_ticket(self):
        self.story(depth="")
        code, out = self.lint()
        self.assertEqual(code, 1)
        self.assertIn('01: Story a has no depth. add "Story a: strict|light|lightest|none" to commands.md', out)
        self.assertIn("03: Story a has no depth.", out)

    def test_a_bad_depth_is_named_once(self):
        self.story(depth="deep")
        g, text = self.graph()
        self.assertEqual(stories.problems(g, text),
                         ['01: Story a depth "deep" must be strict, light, lightest or none'])

    def test_story_size_is_three_to_five(self):
        self.story("a", 2)
        self.story("b", 6, 3)
        g, text = self.graph()
        found = stories.problems(g, text)
        self.assertIn("commands.md: Story a has 2 tickets, a story has 3 to 5", found)
        self.assertIn("commands.md: Story b has 6 tickets, a story has 3 to 5", found)

    def test_a_depth_line_without_ticket(self):
        self.story()
        self.commands("Story ghost: light\n")
        g, text = self.graph()
        self.assertEqual(stories.problems(g, text), ["commands.md: Story ghost names no ticket"])

    def test_numbers_must_be_consecutive(self):
        for n in (1, 2, 4):
            self.ticket(n, "a")
        self.commands("Story a: light\n")
        g, text = self.graph()
        self.assertEqual(stories.problems(g, text), ["01: Story a tickets are not numbered one after another"])

    def test_a_blocker_numbered_after(self):
        self.ticket(1, "a", blocked="3")
        self.ticket(2, "a")
        self.ticket(3, "a")
        self.commands("Story a: light\n")
        g, text = self.graph()
        self.assertEqual(stories.problems(g, text), ["01: Story a ticket is blocked by 3, numbered after it"])

    def test_a_bad_name(self):
        self.story("Bad_Name")
        g, text = self.graph()
        self.assertIn('01: Story name "Bad_Name" must be lower case letters, digits and hyphens',
                      stories.problems(g, text))

    def test_gate_and_mode(self):
        self.story()
        self.commands("Gate: batch 3\nMode: careful\n")
        g, text = self.graph()
        self.assertEqual(stories.problems(g, text), [
            "commands.md: a plan with stories sets its own gate. remove the Gate: line",
            "commands.md: stories need Mode: feature or small, not careful"])
        self.assertEqual(self.lint()[0], 1)

    def test_gate_off_unsafe_and_feature_mode_pass(self):
        self.story()
        self.commands("Gate: off unsafe\nMode: `feature`\n")
        g, text = self.graph()
        self.assertEqual(stories.problems(g, text), [])

    def test_a_plan_without_story_gets_nothing(self):
        self.ticket(1)
        self.commands("Gate: batch 3\nMode: careful\n")
        g, text = self.graph()
        self.assertEqual(stories.problems(g, text), [])
        self.assertEqual(self.lint()[0], 0)

    def test_a_resolved_ticket_counts(self):
        self.ticket(1, "a", status_word="resolved")
        self.ticket(2, "a")
        self.ticket(3, "a")
        self.commands("Story a: light\n")
        g, text = self.graph()
        self.assertEqual(stories.problems(g, text), [])
        self.assertEqual(stories.read(g, text)[0].numbers, [1, 2, 3])
