"""A full pass and a final audit must describe the exact committed files."""

import os
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tests/py"))
import test_gate_skip as gate
import test_health as audit
from feature_flow.conductor import health


class FullPass(unittest.TestCase):
    def setUp(self):
        self.fixture = gate.GateSkip()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.setUp()
        self.addCleanup(self.fixture.tearDown)
        self.acceptance = Path("plans/f/acceptance/test_rows.py")
        self.acceptance.parent.mkdir()
        self.notes = Path("plans/f/map.md")
        self.ticket = Path("plans/f/tasks/01-a.md")

    def green_then_metadata(self):
        f = self.fixture
        f.repo.commit("baseline")
        self.assertIsNone(f.full()[0])
        self.assertTrue(f.c.get("gate_green"))
        self.notes.write_text("# First update\n", encoding="utf-8")
        f.repo.set_status(str(self.ticket), "resolved")
        f.repo.commit("only plan metadata")
        self.assertIsNone(f.full()[0])
        self.assertEqual(f.runs(), 1)

    def assert_failure_after_edit(self, note):
        f = self.fixture
        f.commands("import runpy; runpy.run_path(%r)" % str(self.acceptance))
        self.acceptance.write_text("assert True\n", encoding="utf-8")
        self.green_then_metadata()
        with note.open("a", encoding="utf-8") as file:
            file.write("\nFollow-up\n")
        self.acceptance.write_text("assert False\n", encoding="utf-8")
        f.repo.commit("new failing check and metadata")
        self.assertTrue(f.full()[0], "a failed check must be reported")
        self.assertEqual(f.runs(), 2)
        self.assertFalse(f.c.get("gate_green"))

    # After a full pass, a commit changing an acceptance file plus the map or a ticket reruns the gate. A now-failing check clears the pass. Metadata-only edits retain reuse. Moving an acceptance file into or out of that directory also invalidates the pass.
    def test_mixed_acceptance_and_map_reruns_and_clears_a_failed_pass(self):
        self.assert_failure_after_edit(self.notes)

    # After a full pass, a commit changing an acceptance file plus the map or a ticket reruns the gate. A now-failing check clears the pass. Metadata-only edits retain reuse. Moving an acceptance file into or out of that directory also invalidates the pass.
    def test_mixed_acceptance_and_ticket_reruns_and_clears_a_failed_pass(self):
        self.assert_failure_after_edit(self.ticket)

    # After a full pass, a commit changing an acceptance file plus the map or a ticket reruns the gate. A now-failing check clears the pass. Metadata-only edits retain reuse. Moving an acceptance file into or out of that directory also invalidates the pass.
    def test_moves_across_the_acceptance_boundary_invalidate_both_ways(self):
        f = self.fixture
        self.acceptance.write_text("assert True\n", encoding="utf-8")
        self.green_then_metadata()
        outside = self.notes.with_name(self.acceptance.name)
        counts = []
        for old, new in ((self.acceptance, outside), (outside, self.acceptance)):
            old.rename(new)
            self.notes.write_text(f"# Moved to {new}\n", encoding="utf-8")
            f.repo.commit("move test and update notes")
            self.assertIsNone(f.full()[0])
            counts.append(f.runs())
        self.assertEqual(counts, [2, 3])


class FinalAudit(unittest.TestCase):
    def setUp(self):
        self.fixture = audit.HealthTests()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.setUp()
        self.run_record = audit.Run(self.fixture.top)

    def report(self, changed, findings):
        f = self.fixture
        health.start(self.run_record)
        for file in changed:
            (f.top / file).write_text("x = 1\n", encoding="utf-8")
        f.git("add", "-A")
        f.git("commit", "-qm", "change files in scope")
        f.answer(audit.audit(lint="covered", tests="covered"), {"lint": [
            {"provider": "ruff", "status": "fail", "findings": [
                {"file": file, "category": "lint"} for file in findings
            ]}
        ]})
        health.end(self.run_record)
        return health.read(self.run_record.state_file.parent, self.run_record.feature)

    # The final audit attributes a finding to the whole changed filename, including spaces, Unicode and separator characters, excludes substring matches and records the audited repository's HEAD even from another working directory.
    def test_findings_match_the_whole_filename_including_separators(self):
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.fixture.top)
        changed = ["輸出 rows.py", "more rows.py"]
        if os.name != "nt":
            changed += ["a\nb.py", "first\tlast.py"]
        other = ["rows.py", "more", "b.py", "last.py", "elsewhere/輸出 rows.py"]
        report = self.report(changed, changed + other)
        self.assertEqual(report["new"], {"lint": len(changed)})
        self.assertEqual(report["elsewhere"], len(other))

    # The final audit attributes a finding to the whole changed filename, including spaces, Unicode and separator characters, excludes substring matches and records the audited repository's HEAD even from another working directory.
    def test_report_head_comes_from_the_audited_repository(self):
        report = self.report(["changed.py"], ["changed.py", "unchanged.py"])
        expected = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=self.fixture.top, text=True).strip()
        self.assertEqual(report.get("head"), expected)
        self.assertEqual((report["new"], report["elsewhere"]), ({"lint": 1}, 1))
