"""Story 5: `flow-status.py <feature> --lint` refuses a ticket that sets a conductor state or runs a conductor
command (bug C), and `plan-accept` refuses a draft that breaks the rule.

Driven through scripts/flow-status.py and scripts/flow.py as a user runs them."""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from acc_support import Drive, ROOT, PYTHON, T1, ACCEPT, PASSES_WHEN_BUILT, SPEC, Repo

CHECK = "```check\n$ true\n```\n"
RULE = "sets a conductor state or runs a conductor command"
DRAFT = ".feature-flow/state/draft/g"


def ticket_text(body="body", header="", status="open", answer="", check=CHECK):
    return ("# T\n\nType: task\nStatus: %s\nBlocked by: —\nTest first: no\nLevel: 2\n%s\n%s\n\n## Done when\n\n- x\n\n%s\n"
            "## Answer\n%s" % (status, header, body, check, answer))


class Lint(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cwd = Path(self.tmp.name)
        (self.cwd / "plans/f/tasks").mkdir(parents=True)
        (self.cwd / "plans/f/commands.md").write_text("# Commands: f\n\nTest: `python3 -c pass`\n", encoding="utf-8")

    def ticket(self, slug, text):
        (self.cwd / "plans/f/tasks" / ("%s.md" % slug)).write_text(text, encoding="utf-8")

    def status(self, mode="--lint"):
        done = subprocess.run([sys.executable, str(ROOT / "scripts" / "flow-status.py"), "f", mode], cwd=str(self.cwd),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        return done.returncode, done.stdout + done.stderr

    def line_of(self, slug, needle):
        lines = (self.cwd / "plans/f/tasks" / ("%s.md" % slug)).read_text(encoding="utf-8").splitlines()
        return next(i for i, line in enumerate(lines, 1) if needle in line)

    def assertFlagged(self, slug, body, needle, label=None):
        self.ticket(slug, ticket_text(body=body))
        rc, out = self.status()
        self.assertEqual(rc, 1, out)
        number = self.line_of(slug, needle)
        self.assertIn("%s: line %d %s" % (label or slug.split("-")[0], number, RULE), out)
        self.assertIn("only the orchestrator does that", out)

    # - exits 1 and names the ticket and line ... Examples: a line `Set the last ticket's Status: parked.`
    def test_a_line_that_sets_status_parked_is_named(self):
        self.assertFlagged("01-a", "Do the work.\nSet the last ticket's Status: parked.\nThen stop.",
                           "Set the last ticket's Status: parked.")

    # - a line `mark this ticket wontfix when the bar fails`
    def test_a_line_that_marks_a_ticket_wontfix_is_named(self):
        self.assertFlagged("01-a", "Do the work.\nmark this ticket wontfix when the bar fails", "wontfix")

    # - Interfaces: `Status:` followed by one of parked, wontfix, needs-triage, needs-info, ready-for-human, waiting
    def test_each_status_word_after_status_is_flagged(self):
        for word in ("parked", "wontfix", "needs-triage", "needs-info", "ready-for-human", "waiting"):
            with self.subTest(word=word):
                self.assertFlagged("01-a", "Do the work.\nWrite `Status: %s` into the ticket." % word, "Status: " + word)

    # - Interfaces: set, mark, change or move, followed within 60 characters on the same line by a conductor-owned word
    def test_set_mark_change_or_move_before_a_state_word_is_flagged(self):
        for verb, word in (("set", "parked"), ("Mark", "needs-triage"), ("change", "needs-info"), ("move", "ready-for-human")):
            with self.subTest(verb=verb):
                self.assertFlagged("01-a", "Do the work.\n%s the ticket to %s if it fails." % (verb, word), word)

    # - a check block line that runs the conductor's `next`, `verdict` or `reset` through `scripts/flow.py`
    def test_a_check_block_line_that_runs_a_conductor_command_is_flagged(self):
        for command in ("next", "verdict", "reset"):
            with self.subTest(command=command):
                check = "```check\n$ python3 scripts/flow.py f %s\n```\n" % command
                self.ticket("01-a", ticket_text(check=check))
                rc, out = self.status()
                self.assertEqual(rc, 1, out)
                self.assertIn("01: line %d %s" % (self.line_of("01-a", "scripts/flow.py"), RULE), out)

    # - `flow-trust.py`, then optionally `--after-build` and its two words, then the feature, then a command
    def test_flow_trust_with_after_build_is_flagged(self):
        self.assertFlagged("01-a", "Run it.\nRun `python3 scripts/flow-trust.py --after-build plans/f/tasks/01-a.md abc123 f next` now.",
                           "flow-trust.py --after-build")
        self.assertFlagged("01-a", "Run it.\nRun `python3 -I scripts/flow-trust.py f plan-accept` now.", "plan-accept")

    # - `feature-flow` followed by resume, reset, start, next, verdict or `blocks propose`
    def test_feature_flow_commands_are_flagged(self):
        for words in ("resume", "reset", "start", "next", "verdict", "blocks propose"):
            with self.subTest(words=words):
                self.assertFlagged("01-a", "Run it.\nThen run `feature-flow %s f` yourself." % words, "feature-flow " + words)

    # - one error per offending line
    def test_one_error_per_offending_line(self):
        self.ticket("01-a", ticket_text(body="Set Status: parked.\nok line\nmark it wontfix now."))
        rc, out = self.status()
        self.assertEqual(rc, 1, out)
        self.assertEqual(out.count(RULE), 2, out)

    # - `--check` (without `--lint`) does not run this rule.
    # - The header's own `Status:` line is never flagged ...; text under `## Answer` and after is never flagged.
    # - A ticket that names `scripts/flow.py` or `scripts/flow-trust.py` as a file to change passes.
    # Edge cases: header `Status: parked (folded into 03)`, a body naming flow-trust.py as the file to change, an
    # appended `## Review findings` after `## Answer`. The offending ticket is in the plan so the run can fail now.
    def test_only_the_offending_ticket_is_named_and_the_rest_pass(self):
        self.ticket("01-bad", ticket_text(body="Set the last ticket's Status: parked."))
        self.ticket("02-folded", ticket_text(status="parked (folded into 03)", header="",
                                              body="Change `scripts/flow-trust.py` and `scripts/flow.py` so the check reads the sha."))
        self.ticket("03-after", ticket_text(body="Fine.", answer="\nI wrote Status: parked in my notes and ran "
                                            "`python3 scripts/flow.py f next`.\n\n## Review findings\n\nREVIEW: FAIL\n"
                                            "Set Status: wontfix.\n"))
        rc, out = self.status()
        self.assertEqual(rc, 1, out)
        self.assertIn("01: line", out)
        self.assertEqual(out.count(RULE), 1, out)
        self.assertNotIn("02: line", out)
        self.assertNotIn("03: line", out)

    # - `--check` (without `--lint`) does not run this rule.
    def test_check_without_lint_does_not_run_the_rule(self):
        self.ticket("01-bad", ticket_text(body="Set the last ticket's Status: parked."))
        rc, out = self.status("--lint")
        self.assertEqual(rc, 1, out)
        self.assertIn(RULE, out)
        rc, out = self.status("--check")
        self.assertEqual(rc, 0, out)
        self.assertNotIn(RULE, out)


class PlanAccept(unittest.TestCase):
    # - `plan-accept` refuses a draft that breaks the rule (it runs the `--lint` rules).
    def test_plan_accept_refuses_a_draft_that_breaks_the_rule(self):
        repo = Repo(tickets=())
        self.addCleanup(repo.close)
        shutil.rmtree(str(repo.path("plans/f")), ignore_errors=True)
        repo.commit("no plan")
        draft = repo.path(DRAFT)
        (draft / "tasks").mkdir(parents=True)
        (draft / "tasks/01-a.md").write_text(
            ticket_text(body="Do the work.\nSet the last ticket's Status: parked."), encoding="utf-8")
        for name, text in (("spec.md", "# Spec\n"), ("map.md", "# Map: g\n"), ("learnings.md", "# Learnings: g\n"),
                           ("commands.md", "# Commands: g\n\nTest: `true`\n")):
            (draft / name).write_text(text, encoding="utf-8")
        env = {k: v for k, v in os.environ.items() if not k.startswith("FLOW_")}
        env["FLOW_TRUSTED"] = "1"
        done = subprocess.run([sys.executable, "scripts/flow.py", "g", "plan-accept"], cwd=str(repo.dir),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, env=env)
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertTrue(done.stdout.startswith("STOP"), done.stdout)
        self.assertIn(RULE, done.stdout)
        self.assertFalse(repo.path("plans/g").exists())


class ConductorFixTickets(Drive):
    """The fix tickets the conductor writes pass the rule. An offending ticket sits beside them, so the lint can
    fail now and the fix ticket's own label must stay out of the errors."""

    def lint(self):
        done = subprocess.run([sys.executable, str(ROOT / "scripts" / "flow-status.py"), "f", "--lint"],
                              cwd=str(self.dir), stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        return done.returncode, done.stdout + done.stderr

    def bad_ticket(self, number):
        self.write("plans/f/tasks/%s-zz-bad.md" % number, ticket_text(body="Set the last ticket's Status: parked."))

    # - The acceptance-fix ticket `schedulers/end.py` writes ... passes the rule.
    def test_the_acceptance_fix_ticket_passes_the_rule(self):
        self.setup_plan((("01-t", "T", "—", ["Level: 2"]),), commands="Acceptance: `%s %s`\n" % (PYTHON, ACCEPT),
                        spec=SPEC, FLOW_SCOUTS="off", FLOW_TICKETS_PER_SESSION="99")
        self.next()
        self.write(ACCEPT, PASSES_WHEN_BUILT)
        self.repo.commit("test(f): acceptance tests")
        self.next()
        self.build("plans/f/tasks/01-t.md", {"feature.txt": "half\n"})
        self.next()
        self.verdict("fine\nREVIEW: PASS\n")
        line = self.next()
        fix = "plans/f/tasks/02-acceptance-fixes-1.md"
        self.assertTrue(line.startswith("BUILD %s" % fix), line)
        self.bad_ticket("09")
        rc, out = self.lint()
        self.assertEqual(rc, 1, out)
        self.assertIn("09: line", out)
        self.assertNotIn("02: line", out)

    # - ... the feature-review fix ticket `phases/final.py` writes both pass the rule.
    def test_the_feature_review_fix_ticket_passes_the_rule(self):
        self.setup_plan((("01-a", "A", "—", ["Level: 1"]), ("02-b", "B", "01", ["Level: 2"])),
                        FLOW_TICKETS_PER_SESSION="99", FLOW_SCOUTS="off", FLOW_FAST="1")
        self.next()
        self.build(T1)
        self.next()
        self.build("plans/f/tasks/02-b.md")
        self.next()
        self.verdict("FEATURE\n1. major x.py (ticket 01): wrong - fix it\n\nREVIEW: FAIL\n")
        line = self.next()
        fix = "plans/f/tasks/03-feature-review-fixes-1.md"
        self.assertTrue(line.startswith("BUILD %s" % fix), line)
        self.bad_ticket("09")
        rc, out = self.lint()
        self.assertEqual(rc, 1, out)
        self.assertIn("09: line", out)
        self.assertNotIn("03: line", out)


if __name__ == "__main__":
    unittest.main()
