"""Story 3: every REVIEW prompt tells the reviewer whether the conductor's gate passed the whole Test command at the
commit under review (bug B). Driven through `next` and `prompt` of scripts/flow.py."""

import re

from acc_support import (ACCEPT, PASSES_WHEN_BUILT, PYTHON, SPEC, T1, T2, Drive)

RAN = "the conductor's gate ran the whole Test command"
COUNT = ("count a Done when bullet that asks for the Test command, or a part of it, to pass as MET (conductor)")
DID_NOT = "the conductor's gate did not pass the whole Test command at commit"
SECOND = "=== SECOND REVIEWER ==="


def notes_of(prompt):
    """The text from the first `The conductor notes:` on, or a failure when there is none."""
    at = prompt.find("The conductor notes:")
    return prompt[at:] if at >= 0 else ""


class GateNote(Drive):
    def plan(self, plan, check=True, commands="", **env):
        env.setdefault("FLOW_SCOUTS", "off")
        env.setdefault("FLOW_TICKETS_PER_SESSION", "99")
        self.setup_plan(plan, check=check, commands=commands, **env)

    def to_review(self, rel=T1):
        self.assertTrue(self.next().startswith("BUILD"))
        self.build(rel)
        line = self.next()
        self.assertTrue(line.startswith("REVIEW"), line)
        return line

    def assertPassedAt(self, text, sha):
        notes = notes_of(text)
        self.assertIn(RAN, notes)
        self.assertIn("at commit %s" % sha[:12], notes)
        self.assertIn("passed", notes)
        self.assertIn(COUNT, notes)

    def assertNotPassedAt(self, text, sha):
        notes = notes_of(text)
        self.assertIn("%s %s" % (DID_NOT, sha[:12]), notes)
        self.assertIn("yourself", notes)  # the note says to run such a bullet yourself
        self.assertNotIn("MET (conductor)", notes)
        self.assertNotIn(RAN, notes)

    # - When the conductor's gate ran the whole Test command (`GATE-FULL` then `GATE-PASS`) at the commit under
    #   review, every REVIEW prompt for that commit carries a conductor note ... This holds for a ticket with
    #   `Check: none`
    def test_a_ticket_with_check_none_is_told_the_gate_passed(self):
        self.plan((("01-a", "A", "—", ["Level: 2", "Check: none a fixture"]),), check=False)
        self.to_review()
        self.assertIn("GATE-FULL", self.log())
        self.assertPassedAt(self.prompt(), self.repo.head())

    # - ... for a ticket with a check block
    def test_a_ticket_with_a_check_block_is_told_the_gate_passed(self):
        self.plan((("01-a", "A", "—", ["Level: 2"]),))
        self.to_review()
        self.assertPassedAt(self.prompt(), self.repo.head())

    # - ... and for the acceptance-fix ticket `schedulers/end.py` writes.
    def test_the_acceptance_fix_ticket_is_told_the_gate_passed(self):
        self.plan((("01-t", "T", "—", ["Level: 2"]),), commands="Acceptance: `%s %s`\n" % (PYTHON, ACCEPT), spec=SPEC)
        self.next()
        self.write(ACCEPT, PASSES_WHEN_BUILT)
        self.repo.commit("test(f): acceptance tests")
        self.next()
        self.build("plans/f/tasks/01-t.md", {"feature.txt": "half\n"})
        self.next()
        self.verdict("fine\nREVIEW: PASS\n")
        fix = "plans/f/tasks/02-acceptance-fixes-1.md"
        self.assertTrue(self.next().startswith("BUILD %s" % fix))
        self.build(fix, {"feature.txt": "done\n"})
        self.assertTrue(self.next().startswith("REVIEW"))
        self.assertPassedAt(self.prompt(), self.repo.head())

    # - ... every REVIEW prompt for that commit (each pass ...)
    def test_each_review_pass_carries_the_note(self):
        self.plan((("01-a", "A", "—", ["Level: 3", "Review: full"]),))
        self.to_review()
        self.assertPassedAt(self.prompt(), self.repo.head())  # spec pass
        self.assertEqual(self.verdict("fine\nREVIEW: PASS\n"), (0, "OK"))
        self.assertTrue(self.next().startswith("REVIEW"))
        quality = self.prompt()
        self.assertIn("(quality pass)", quality)
        self.assertPassedAt(quality, self.repo.head())

    # - ... (each pass and both parts of a pair)
    def test_both_parts_of_a_pair_review_carry_the_note(self):
        self.plan((("01-a", "A", "—", ["Level: 2"]),), FLOW_REVIEWERS="2")
        self.assertTrue(self.to_review().endswith(" pair"))
        parts = self.prompt().split(SECOND)
        self.assertEqual(len(parts), 2)
        for part in parts:
            self.assertPassedAt(part, self.repo.head())

    # - When the gate ran only the Quick command ... the note says the gate did not pass the whole Test command at
    #   the commit under review, and never says `MET (conductor)`. Edge case: gate ran Quick only.
    def test_a_quick_only_gate_is_not_reported_as_a_pass(self):
        self.plan((("01-a", "A", "—", ["Level: 2"]), ("02-b", "B", "01", ["Level: 2"])),
                  commands="Quick: `%s -c \"pass\"`\n" % PYTHON)
        self.to_review()
        self.assertIn("GATE-QUICK", self.log())
        self.assertNotPassedAt(self.prompt(), self.repo.head())

    # - ... or ran at another commit. Edge case: gate passed, then a commit landed before the review (a consult answer).
    def test_a_commit_after_the_gate_makes_the_note_say_it_did_not_pass_at_this_commit(self):
        # The Done when check of the ticket runs after the gate and lands a commit, so HEAD at the review is later
        # than the commit the gate passed at.
        self.plan((("01-a", "A", "—", ["Level: 2"]),), start=False)
        path = self.repo.path(T1)
        late = ("%s -c \"import subprocess as s; open('late.txt', 'w').write('x'); s.run(['git', 'add', '-A']); "
                "s.run(['git', 'commit', '-qm', 'late']); print('fine')\"" % PYTHON)
        text = re.sub(r"(?s)```check.*?```", lambda _: "```check\n$ %s\nprints fine\n```" % late,
                      path.read_text(encoding="utf-8"))
        path.write_text(text, encoding="utf-8")
        self.repo.commit("plan: a check that lands a commit")
        self.start()
        self.assertTrue(self.next().startswith("BUILD"))
        self.build(T1)
        built = self.repo.head()
        self.assertTrue(self.next().startswith("REVIEW"))
        self.assertIn("GATE-PASS", self.log())
        self.assertNotEqual(self.repo.head(), built, "a commit should have landed after the gate")
        self.assertNotPassedAt(self.prompt(), self.repo.head())

    # - With the gate off, the note says the gate is off for this run.
    def test_with_the_gate_off_the_note_says_so(self):
        self.plan((("01-a", "A", "—", ["Level: 2"]),), commands="Gate: off unsafe\n")
        self.to_review()
        notes = notes_of(self.prompt())
        self.assertRegex(notes, r"(?i)gate is off for this run")
        self.assertNotIn("MET (conductor)", notes)
        self.assertNotIn(RAN, notes)

    # - The feature review prompt carries the same note for the HEAD it reviews. Edge case: batch gate passed at
    #   HEAD, then the feature review.
    def test_the_feature_review_after_a_batch_gate_says_it_passed_at_that_head(self):
        self.plan((("01-a", "A", "—", ["Level: 1", "Touches: a/"]), ("02-b", "B", "—", ["Level: 1", "Touches: b/"])),
                  FLOW_FAST="1")
        self.assertTrue(self.next().startswith("BUILD"))
        self.build(T1, {"a/x.txt": "x\n"})
        self.build(T2, {"b/y.txt": "y\n"})
        line = self.next()
        self.assertTrue(line.startswith("REVIEW plans/f all"), line)
        self.assertPassedAt(self.prompt(), self.repo.head())

    # - Edge case: lane merge gate, then the feature review at a later HEAD: the note says it did not pass at this
    #   commit (the safe side).
    def test_a_feature_review_after_lane_merges_says_it_did_not_pass_at_this_commit(self):
        self.plan((("01-a", "A", "—", ["Level: 2", "Touches: a/"]), ("02-b", "B", "—", ["Level: 2", "Touches: b/"])),
                  FLOW_FAST="1", FLOW_LANES="2")
        self.next()
        self.next()
        self.next()
        self.build(T1, {"a/x.txt": "a\n"}, lane=1)
        self.next("1")
        self.build(T2, {"b/y.txt": "b\n"}, lane=2)
        line = self.next("2")
        self.assertTrue(line.startswith("REVIEW plans/f all"), line)
        self.assertIn("MERGE-GATE-FULL-PASS", self.log())
        self.assertNotPassedAt(self.prompt(), self.repo.head())
