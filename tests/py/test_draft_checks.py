"""Sanitized Baatra regressions. No provider output, downloaded repository or runner required."""

import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

import helpers
from helpers import ROOT

sys.path.insert(0, str(ROOT))
from skywrights.verify import draft_checks


COMMANDS = """Build: `tool build`
Test: `tool test`
Check ui/: `tool test:ui`
Acceptance: `node checks/accept.mjs`
"""
SOURCES = """Node test reporter fields https://nodejs.org/api/test.html
path.matchesGlob https://nodejs.org/api/path.html
git archive https://git-scm.com/docs/git-archive
npm ci https://docs.npmjs.com/cli/commands/npm-ci
"""
FULL = "$ tool build\nexit 0\n$ tool test\nexit 0"
WAIT = "Release the held request, await the handler and settle after two animation frames."
PROOF = ("The helper tests/prove.mjs uses git archive and npm ci --prefer-offline. "
         "Check path.matchesGlob and --test-reporter events test:fail.")
DEP = "needs npm registry access or a warm cache"


class DraftChecks(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.top = Path(temporary.name)
        self.draft = self.top / "draft"
        self.tasks = self.draft / "tasks"
        self.tasks.mkdir(parents=True)
        self.config = self.draft / "commands.md"
        self.config.write_text(COMMANDS)
        self.spec = self.draft / "spec.md"
        self.spec.write_text("Use the real server with the Open Now filter.\nExpect one filtered result.")
        self.sources = self.draft / "map.md"
        self.sources.write_text("Unrelated API https://example.org/other")
        env = mock.patch.dict(os.environ, helpers.pack(tickets="tasks"))
        env.start()
        self.addCleanup(env.stop)

    def write(self, number, body, checks, *, blocked=None, header=""):
        if blocked is None:
            blocked = "-" if number == 1 else "%02d" % (number - 1)
        path = self.tasks / ("%02d-action.md" % number)
        path.write_text("# Action\n\nType: task\nStatus: open\nBlocked by: %s\n%s\n%s\n\n"
                        "## Done when\n\n- Observable behavior\n\n```check\n%s\n```\n\n## Answer\n"
                        % (blocked, header, body, checks))
        return path

    def draft_plan(self, *, prerequisites=True, fixed=False):
        command = "$ node tests/prove.mjs" + ("\n" + DEP if prerequisites else "")
        signal = " Wait for requestfinished and page-side signal." if fixed else ""
        self.write(1, PROOF + "\n" + WAIT + signal, command)
        self.write(2, "Settle after changes.\n## Not in this ticket\nA delayed response.", command)
        self.write(3, WAIT + signal, command + "\n$ tool test:ui" + ("\n" + FULL if fixed else ""))
        if fixed:
            self.spec.write_text("Open Now with a real server. Expect one filtered result with a controlled clock.")
            self.sources.write_text(SOURCES)

    def check(self, *codes):
        rows = draft_checks.issues(self.draft, self.top, browser=True)
        self.assertEqual([i["code"] for i in rows], list(codes), rows)
        for row in rows:
            self.assertTrue(row["message"] and row["correction"])
        return rows

    def test_original_and_revised_draft_findings_are_consolidated(self):
        codes = ("final_gate_coverage", "uncontrolled_clock", "unobserved_response", "missing_proof_sources")
        self.draft_plan(prerequisites=False)
        original = self.check(*codes, "missing_proof_prerequisites")
        self.assertIn("01, 02, 03", original[-1]["message"])
        self.draft_plan()
        revised = self.check(*codes)
        self.assertIn("Build and Test", revised[0]["message"])
        self.assertIn("01, 03", revised[2]["message"])
        for token in ("reporter", "path.matchesGlob", "git archive", "npm ci"):
            self.assertIn(token, revised[3]["message"])
        self.draft_plan(fixed=True)
        self.check()

    def test_browser_rules_are_opt_in(self):
        self.draft_plan(prerequisites=False)
        self.assertEqual(draft_checks.issues(self.draft, self.top), [])

    def test_private_archive_uses_preinstalled_dependencies(self):
        self.spec.write_text("Open Now depends on business hours. Use page.route to fix filtered counts. "
                             "On the real seeded server assert only the unfiltered result.")
        self.sources.write_text(SOURCES.partition("npm ci")[0])
        wait = ("For the older response register requestfinished and requestfailed before cancellation. "
                "Wait for a page-side signal to settle, then assert the result.")
        body = ("tests/prove.mjs extracts git archive and copies preinstalled dependencies. "
                "Use the Node test reporter and path.matchesGlob. Do not run `npm ci`. " + wait)
        self.write(1, body, "$ node tests/prove.mjs")
        self.write(2, "Read-only checks.", "$ tool test:ui")
        last = self.write(3, wait, FULL + "\n$ node tests/prove.mjs")
        last.write_text(last.read_text().replace("## Answer", "## Reference\nnpm ci docs\n## Answer"))
        self.check()

    def test_gate_requires_exact_success_on_final_ticket(self):
        self.spec.write_text("Unrelated scope.")
        self.write(1, "", FULL)
        self.write(2, "", "$ tool build\nexit nonzero\n$ tool test:ui\n$ tool test\nneeds network")
        self.check("final_gate_coverage")
        self.write(2, "", FULL + "\n$ node checks/accept.mjs")
        self.check("tester_owned_acceptance")
        self.write(2, "", FULL, header="Acceptance: node checks/accept.mjs")
        self.check("tester_owned_acceptance")
        self.write(2, "", FULL, header="Acceptance: node checks/one.mjs")
        self.check()

    def test_shared_commands_and_nondefault_ticket_folder(self):
        self.spec.write_text("A real server with Open Now. Never assert one filtered result.")
        self.write(1, "Release the delayed response. Wait for requestfailed before two animation frames.", FULL)
        shared = self.top / ".skywrights"
        shared.mkdir()
        self.config.rename(shared / "commands.md")
        self.tasks.rename(self.draft / "tickets")
        with mock.patch.dict(os.environ, helpers.pack(tickets="tickets")):
            self.check()
            (shared / "commands.md").write_text("Test: tool full")
            self.check("final_gate_coverage")

    def test_unrelated_timing_and_sources_do_not_trigger_checks(self):
        self.spec.write_text("Use the real server. The controlled list has one filtered result.")
        self.write(1, "Wait two animation frames for CSS.\n## Not in this ticket\nUse path.matchesGlob.", FULL)
        self.check()
        self.write(1, "Use path.matchesGlob.", FULL)
        self.sources.write_text("path.matchesGlob\nOther tool https://example.org")
        self.check("missing_proof_sources")

    def test_bad_graph_and_malformed_checks_are_reported_without_execution(self):
        self.write(1, "", "$ tool build\nexit sometimes", blocked="02")
        with mock.patch("subprocess.Popen") as launch:
            rows = draft_checks.issues(self.draft, self.top)
            launch.assert_not_called()
        self.assertEqual({i["code"] for i in rows}, {"draft_graph", "draft_check_syntax"})
