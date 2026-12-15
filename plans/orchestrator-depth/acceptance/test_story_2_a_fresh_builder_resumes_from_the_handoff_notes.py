"""Story 2: each ticket leaves a `Handoff:` note, and a fresh builder resumes a story from the notes."""

import re
import unittest

from _story_case import ROOT, StoryCase

PLAN = [("s1", []), ("s1", []), ("s1", []), ("s2", []), ("s2", []), ("s2", [])]


class AFreshBuilderResumesFromTheHandoffNotes(StoryCase):
    # The build guide tells the builder to end each ticket's `## Answer` with one line
    # `Handoff: <what is done; what the next ticket needs to know>`.
    def test_the_build_guide_asks_for_a_handoff_line_at_the_end_of_the_answer(self):
        text = (ROOT / "guides" / "build.md").read_text(encoding="utf-8")
        self.assertRegex(text, r"Handoff: <[^>\n]*done[^>\n]*>")
        lines = [l for l in text.splitlines() if "Handoff:" in l]
        self.assertTrue(any("## Answer" in l or "Answer" in l for l in lines), lines)

    # When a story's first tickets are resolved and the rest open, the next `BUILD` starts at the first open
    # ticket and its prompt holds the `Handoff:` line of every resolved ticket of the story, in order, under the
    # story's name.
    def test_the_next_build_starts_at_the_first_open_ticket_with_the_earlier_handoff_lines(self):
        self.setup(PLAN)
        self.flow("next")
        self.finish(1, handoff="ALPHA parser is done; ticket 02 needs the Parser class")
        self.finish(2, handoff="BRAVO storage is done; ticket 03 must call Store.open")
        rc, out = self.flow("next")
        self.assertTrue(out.startswith("BUILD %s 03 " % self.paths[3]), out)
        prompt = self.flow("prompt")[1]
        one = prompt.find("Handoff: ALPHA parser is done; ticket 02 needs the Parser class")
        two = prompt.find("Handoff: BRAVO storage is done; ticket 03 must call Store.open")
        self.assertGreaterEqual(one, 0, prompt)
        self.assertGreater(two, one, prompt)
        self.assertTrue(re.search(r"s1", prompt[:one]), "the story's name comes before its notes")
        self.assertNotIn("ticket 03 must call Store.open", prompt[:one])

    # A resolved ticket without a `Handoff:` line is listed as `no handoff note`, not skipped and not an error.
    def test_a_resolved_ticket_without_a_handoff_line_is_listed_as_no_handoff_note(self):
        self.setup(PLAN)
        self.flow("next")
        self.finish(1, handoff="ALPHA parser is done")
        self.finish(2)
        rc, out = self.flow("next")
        self.assertEqual(rc, 0, out)
        self.assertTrue(out.startswith("BUILD %s 03 " % self.paths[3]), out)
        prompt = self.flow("prompt")[1]
        self.assertIn("Handoff: ALPHA parser is done", prompt)
        self.assertIn("no handoff note", prompt)
        self.assertGreater(prompt.find("no handoff note"), prompt.find("ALPHA parser is done"))
        lines = [l for l in prompt.splitlines() if "no handoff note" in l]
        self.assertTrue(any(re.search(r"\b02\b", l) for l in lines), lines)


if __name__ == "__main__":
    unittest.main()
