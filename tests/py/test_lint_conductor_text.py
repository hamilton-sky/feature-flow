import os
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path

import helpers

sys.path.insert(0, str(helpers.ROOT))
from feature_flow import cli
from feature_flow.conductor.phases.final import Final
from feature_flow.conductor.schedulers.end import EndOfRun
from feature_flow.plan import lint

RULE = "sets a conductor state or runs a conductor command"
CHECK = "```check\n$ true\n```\n"


def ticket_text(body="body", status="open", answer="", check=CHECK):
    return ("# T\n\nType: task\nStatus: %s\nBlocked by: —\nTest first: no\nLevel: 2\n\n%s\n\n## Done when\n\n- x\n\n%s\n"
            "## Answer\n%s" % (status, body, check, answer))


class Plan(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cwd = Path(self.tmp.name)
        (self.cwd / "plans/f/tasks").mkdir(parents=True)
        (self.cwd / "plans/f/commands.md").write_text("# Commands: f\n\nTest: `python3 -c pass`\n", encoding="utf-8")

    def ticket(self, slug, text):
        (self.cwd / "plans/f/tasks" / ("%s.md" % slug)).write_text(text, encoding="utf-8")

    def problems(self, strict=True):
        errors, _ = lint.plan_problems("plans/f", str(self.cwd), strict)
        return [e for e in errors if RULE in e]

    def cli(self, mode):
        done = subprocess.run([sys.executable, str(helpers.ROOT / "scripts" / "flow-status.py"), "f", mode],
                              cwd=str(self.cwd), stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        return done.returncode, done.stdout + done.stderr

    def line_of(self, slug, needle):
        lines = (self.cwd / "plans/f/tasks" / ("%s.md" % slug)).read_text(encoding="utf-8").splitlines()
        return next(i for i, line in enumerate(lines, 1) if needle in line)

    def flagged(self, body, needle, check=CHECK):
        self.ticket("01-a", ticket_text(body=body, check=check))
        found = self.problems()
        self.assertEqual(len(found), 1, found)
        self.assertTrue(found[0].startswith("01: line %d %s (" % (self.line_of("01-a", needle), RULE)), found)
        self.assertIn("only the orchestrator does that", found[0])
        self.assertIn("plan guide, ticket rule 14", found[0])
        return found[0]


class Offends(Plan):
    def test_status_followed_by_a_conductor_word(self):
        for word in ("parked", "wontfix", "needs-triage", "needs-info", "ready-for-human", "waiting"):
            with self.subTest(word=word):
                self.flagged("Do it.\nWrite `Status: %s` into the ticket." % word, "Status: " + word)

    def test_story_examples(self):
        self.flagged("Set the last ticket's Status: parked.", "Set the last")
        self.flagged("mark this ticket wontfix when the bar fails", "mark this")

    def test_verb_then_a_state_word_within_60_characters(self):
        for verb, word in (("set", "parked"), ("Mark", "needs-triage"), ("change", "needs-info"), ("move", "ready-for-human")):
            with self.subTest(verb=verb):
                self.flagged("Do it.\n%s the ticket to %s if it fails." % (verb, word), word)
        self.ticket("01-a", ticket_text(body="Set " + "x" * 70 + " parked."))
        self.assertEqual(self.problems(), [])

    def test_script_feature_command(self):
        for command in cli.COMMANDS:
            with self.subTest(command=command):
                self.flagged("Do it.\nRun python3 scripts/flow.py f %s now." % command, "scripts/flow.py")
        self.flagged("Do it.\nRun python3 -I scripts/flow-trust.py --after-build plans/f/tasks/01-a.md abc123 f next",
                     "flow-trust.py")

    def test_a_check_block_line_is_read(self):
        self.flagged("Do it.", "scripts/flow.py", check="```check\n$ python3 scripts/flow.py f reset\n```\n")

    def test_feature_flow_command(self):
        for words in ("resume", "reset", "start", "next", "verdict", "blocks propose"):
            with self.subTest(words=words):
                self.flagged("Do it.\nRun `feature-flow %s f` yourself." % words, "feature-flow " + words)

    def test_the_error_names_the_matched_text(self):
        self.assertIn("(Set the last ticket's Status: parked)", self.flagged("Set the last ticket's Status: parked.", "Set the last"))

    def test_one_error_per_offending_line(self):
        self.ticket("01-a", ticket_text(body="Set Status: parked.\nfine\nmark it wontfix now."))
        self.assertEqual(len(self.problems()), 2)

    def test_the_cli_exits_1_on_lint_and_check_does_not_run_the_rule(self):
        self.ticket("01-a", ticket_text(body="Set the last ticket's Status: parked."))
        rc, out = self.cli("--lint")
        self.assertEqual(rc, 1, out)
        self.assertIn("01: line %d %s" % (self.line_of("01-a", "Set the last"), RULE), out)
        rc, out = self.cli("--check")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.problems(strict=False), [])


class Passes(Plan):
    def test_the_headers_own_status_line_whatever_its_value(self):
        for status in ("parked (folded into 03)", "waiting", "wontfix", "resolved"):
            with self.subTest(status=status):
                self.ticket("01-a", ticket_text(status=status))
                self.assertEqual(self.problems(), [])

    def test_a_second_status_line_in_the_header_is_read(self):
        self.ticket("01-a", ticket_text(body="Status: parked"))
        self.assertEqual(len(self.problems()), 1)

    def test_text_under_the_answer_and_review_findings(self):
        answer = ("\nI wrote Status: parked in my notes and ran `python3 scripts/flow.py f next`.\n\n"
                  "## Review findings\n\nREVIEW: FAIL\nSet Status: wontfix. Run feature-flow resume.\n")
        self.ticket("01-a", ticket_text(answer=answer))
        self.assertEqual(self.problems(), [])

    def test_naming_the_scripts_as_files_to_change(self):
        self.ticket("01-a", ticket_text(body="Change `scripts/flow.py` and `scripts/flow-trust.py` so the check reads the sha.\n"
                                        "Edit scripts/flow-trust.py to stop with the cause."))
        self.assertEqual(self.problems(), [])

    def test_the_fix_tickets_the_conductor_writes(self):
        folder = self.cwd / "plans/f/tasks"
        old = os.getcwd()
        os.chdir(str(self.cwd))
        self.addCleanup(os.chdir, old)
        end = EndOfRun(types.SimpleNamespace(plan=Path("plans/f"), gate_timeout=5,
                                              commands="plans/f/commands.md",
                                              show_head=lambda path: "Acceptance: `python3 -m unittest`\n"), None)
        self.ticket("01-a", ticket_text())
        end.acceptance_ticket(1, types.SimpleNamespace(out="FAIL: test_x\nAssertionError", timed_out=False))
        Final.fix_ticket(types.SimpleNamespace(plan=Path("plans/f"), all={"final_base": "abc123"}), 1,
                         "1. major x.py (ticket 01): wrong - fix it")
        written = sorted(p.name for p in folder.glob("*fixes*"))
        self.assertEqual(len(written), 2, written)
        self.assertEqual(self.problems(), [])


class Constant(unittest.TestCase):
    def test_the_command_list_is_the_clis(self):
        self.assertEqual(tuple(lint.CONDUCTOR_COMMANDS), tuple(cli.COMMANDS))


if __name__ == "__main__":
    unittest.main()
