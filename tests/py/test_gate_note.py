"""Every REVIEW prompt tells the reviewer whether the conductor's gate passed the whole Test command at the commit
under review, driven through `next` and `prompt` of scripts/flow.py as tests/py/test_review_pass.py drives it."""

import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

from helpers import ROOT, Repo

PYTHON = '"%s"' % sys.executable
T1, T2 = "plans/f/tasks/01-a.md", "plans/f/tasks/02-b.md"
CHECK = "```check\n$ %s -c \"print('fine')\"\nprints fine\n```\n\n" % PYTHON
ACCEPT = "plans/f/acceptance/check.py"
PASSES_WHEN_BUILT = ("import sys\ntry:\n    text = open('feature.txt').read().strip()\nexcept OSError:\n"
                     "    text = ''\nsys.exit(0 if text == 'done' else 1)\n")
SPEC = "# Spec\n\n## Stories\n\n- [ ] feature.txt says done\n"
SECOND = "=== SECOND REVIEWER ==="


def ticket(title, blocked, header, check=True):
    lines = ["# %s\n" % title, "Type: task", "Status: open", "Blocked by: %s" % blocked, "Test first: no"] + header
    return "\n".join(lines) + "\n\nbody\n\n## Done when\n\n- x\n\n" + (CHECK if check else "") + "## Answer\n"


def notes_of(prompt):
    at = prompt.find("The conductor notes:")
    return prompt[at:] if at >= 0 else ""


class GateNote(unittest.TestCase):
    def plan(self, plan, check=True, commands="", spec=None, **env):
        self.repo = Repo(tickets=())
        self.addCleanup(self.repo.close)
        self.repo.dir = self.repo.dir.resolve()
        for folder in ("agents", "guides"):
            shutil.copytree(str(ROOT / folder), str(self.repo.path(folder)))
        self.write("plans/f/commands.md", "# Commands: f\n\nSetup: `%s -c \"pass\"`\nSmoke: `%s -c \"pass\"`\n"
                   "Test: `%s -c \"pass\"`\n%s" % (PYTHON, PYTHON, PYTHON, commands))
        if spec:
            self.write("plans/f/spec.md", spec)
        for slug, title, blocked, header in plan:
            self.write("plans/f/tasks/%s.md" % slug, ticket(title, blocked, header, check))
        self.repo.commit("plan")
        self.env = dict(env, FLOW_CODEINTEL="off", FLOW_SCOUTS="off", FLOW_TICKETS_PER_SESSION="99")
        rc, out = self.repo.flow("start", **self.env)
        self.assertEqual(rc, 0, out)
        self.env["FLOW_SESSION"] = out.split()[1]
        self.reply = Path(str(self.repo.dir) + "-reply.txt")
        self.addCleanup(lambda: self.reply.unlink() if self.reply.exists() else None)

    def write(self, rel, text):
        path = self.repo.path(rel)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def next(self, *lane):
        rc, out = self.repo.flow("next", *lane, **self.env)
        self.assertEqual(rc, 0, out)
        return out

    def prompt(self):
        rc, out = self.repo.flow("prompt", **self.env)
        self.assertEqual(rc, 0, out)
        return out

    def verdict(self, text):
        self.reply.write_text(text, encoding="utf-8")
        return self.repo.flow("verdict", str(self.reply), **self.env)

    def build(self, rel, files=None):
        name = Path(rel).stem
        for path, text in (files or {"work-%s.txt" % name: "work\n"}).items():
            self.write(path, text)
        path = self.repo.path(rel)
        path.write_text(re.sub(r"(?m)^Status: .*$", "Status: resolved", path.read_text(encoding="utf-8"), count=1),
                        encoding="utf-8")
        self.repo.commit("feat: %s" % name)

    def to_review(self):
        self.assertTrue(self.next().startswith("BUILD"))
        self.build(T1)
        line = self.next()
        self.assertTrue(line.startswith("REVIEW"), line)
        return line

    def assertPassedAt(self, text, sha):
        notes = notes_of(text)
        self.assertIn("the conductor's gate ran the whole Test command", notes)
        self.assertIn("at commit %s" % sha[:12], notes)
        self.assertIn("passed", notes)
        self.assertIn("count a Done when bullet that asks for the Test command, or a part of it, to pass as "
                      "MET (conductor)", notes)

    def assertNotPassedAt(self, text, sha):
        notes = notes_of(text)
        self.assertIn("the conductor's gate did not pass the whole Test command at commit %s" % sha[:12], notes)
        self.assertIn("yourself", notes)
        self.assertNotIn("MET (conductor)", notes)
        self.assertNotIn("the conductor's gate ran the whole Test command", notes)

    def test_a_ticket_with_check_none_is_told_the_gate_passed(self):
        self.plan((("01-a", "A", "—", ["Level: 2", "Check: none a fixture"]),), check=False)
        self.to_review()
        self.assertIn("GATE-FULL", self.repo.log())
        self.assertPassedAt(self.prompt(), self.repo.head())

    def test_an_ordinary_ticket_with_a_check_block_is_told_the_gate_passed(self):
        self.plan((("01-a", "A", "—", ["Level: 2"]),))
        self.to_review()
        self.assertPassedAt(self.prompt(), self.repo.head())

    def test_the_acceptance_fix_ticket_with_check_none_is_told_the_gate_passed(self):
        self.plan((("01-t", "T", "—", ["Level: 2"]),), commands="Acceptance: `%s %s`\n" % (PYTHON, ACCEPT),
                  spec=SPEC)
        self.next()
        self.write(ACCEPT, PASSES_WHEN_BUILT)
        self.repo.commit("test(f): acceptance tests")
        self.next()
        self.build("plans/f/tasks/01-t.md", {"feature.txt": "half\n"})
        self.next()
        self.assertEqual(self.verdict("fine\nREVIEW: PASS\n"), (0, "OK"))
        fix = "plans/f/tasks/02-acceptance-fixes-1.md"
        self.assertTrue(self.next().startswith("BUILD %s" % fix))
        self.assertIn("Check: none", self.repo.path(fix).read_text(encoding="utf-8"))
        self.build(fix, {"feature.txt": "done\n"})
        self.assertTrue(self.next().startswith("REVIEW"))
        self.assertPassedAt(self.prompt(), self.repo.head())

    def test_both_parts_of_a_pair_review_carry_the_note(self):
        self.plan((("01-a", "A", "—", ["Level: 2"]),), FLOW_REVIEWERS="2")
        self.assertTrue(self.to_review().endswith(" pair"))
        parts = self.prompt().split(SECOND)
        self.assertEqual(len(parts), 2)
        for part in parts:
            self.assertPassedAt(part, self.repo.head())

    def test_a_quick_gate_is_not_reported_as_a_pass(self):
        self.plan((("01-a", "A", "—", ["Level: 2"]), ("02-b", "B", "01", ["Level: 2"])),
                  commands="Quick: `%s -c \"pass\"`\n" % PYTHON)
        self.to_review()
        self.assertIn("GATE-QUICK", self.repo.log())
        self.assertNotPassedAt(self.prompt(), self.repo.head())

    def test_a_batch_gate_is_not_reported_as_a_pass_for_a_ticket_review(self):
        self.plan((("01-a", "A", "—", ["Level: 2"]), ("02-b", "B", "01", ["Level: 2"])),
                  commands="Quick: `%s -c \"pass\"`\nGate: batch 3\n" % PYTHON)
        self.to_review()
        self.assertNotPassedAt(self.prompt(), self.repo.head())

    def test_a_commit_after_the_gate_gives_the_not_passed_note(self):
        self.plan((("01-a", "A", "—", ["Level: 2"]),))
        self.to_review()
        gate_head = self.repo.head()
        self.assertPassedAt(self.prompt(), gate_head)
        self.assertEqual(self.verdict("## Question\n\nWhich one?\n\nREVIEW: ASK po\n"), (0, "OK"))
        self.assertTrue(self.next().startswith("ASK po"))
        self.assertEqual(self.verdict("## Answer\n\nThis one.\n\nANSWER: GIVEN\n"), (0, "OK"))
        self.assertTrue(self.next().startswith("REVIEW"))
        self.assertNotEqual(self.repo.head(), gate_head)
        self.assertNotPassedAt(self.prompt(), self.repo.head())

    def test_with_the_gate_off_the_note_says_so(self):
        self.plan((("01-a", "A", "—", ["Level: 2"]),), commands="Gate: off unsafe\n")
        self.to_review()
        notes = notes_of(self.prompt())
        self.assertRegex(notes, r"(?i)gate is off for this run")
        self.assertNotIn("MET (conductor)", notes)
        self.assertNotIn("the conductor's gate ran the whole Test command", notes)

    def test_the_feature_review_after_a_batch_gate_holds_the_note_for_its_head(self):
        self.plan((("01-a", "A", "—", ["Level: 1", "Touches: a/"]), ("02-b", "B", "—", ["Level: 1", "Touches: b/"])),
                  FLOW_FAST="1")
        self.assertTrue(self.next().startswith("BUILD"))
        self.build(T1, {"a/x.txt": "x\n"})
        self.build(T2, {"b/y.txt": "y\n"})
        self.assertTrue(self.next().startswith("REVIEW plans/f all"))
        self.assertPassedAt(self.prompt(), self.repo.head())


if __name__ == "__main__":
    unittest.main()
