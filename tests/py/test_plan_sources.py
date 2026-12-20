"""The extra citation proposal cannot grant a second general revision."""

import json
import unittest

from feature_flow.commands import plan_sources
from test_drive import FAKE
from test_plan_checklist import report
import test_run_planning as planning
from test_run_planning import PREPARE


class Citations(unittest.TestCase):
    def test_exact_lines_and_bounds(self):
        fix = plan_sources.append_links
        body = "one\r\ntwo"
        self.assertEqual(fix(body, "SOURCE 2 https://docs.example/a#b"), body + " https://docs.example/a#b")
        for bad in ("", "SOURCE 0 https://docs.example", "SOURCE 3 https://docs.example",
                    "SOURCE 1 file:///tmp/x", "SOURCE 1 https://docs.example extra",
                    "SOURCE 1 https://docs.example\n" * 2,
                    "\n".join(f"SOURCE 1 https://docs.example/{i}" for i in range(9))):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                fix(body, bad)

    def test_validation_or_other_failure_is_never_eligible(self):
        from feature_flow.commands import plan_checklist
        review = plan_checklist.parse(report([10]), "fail")
        self.assertTrue(plan_sources.eligible(review))
        for key in ("validation", "contract_problem", "checklist_error"):
            self.assertFalse(plan_sources.eligible(dict(review, **{key: "issue"})))
        self.assertFalse(plan_sources.eligible(plan_checklist.parse(report([10, 17]), "fail")))


class Correction(unittest.TestCase):
    setUp = planning.HeadlessPlanning.setUp
    request = planning.HeadlessPlanning.request

    def scenario(self, final=(), edit="pass", enabled="1"):
        self.fx.extra.update(FLOW_PLAN_CHECKLIST="1", FLOW_PLAN_REVISIONS="1", FLOW_PLAN_DOCS_FIX=enabled)
        script = PREPARE.replace('    (root / "spec.md").write_text', r'''
    prompt = sys.stdin.read()
    if "Read-only citation correction" in prompt:
        assert "PRIVATE evidence for 10" in prompt
        %s
        print("SOURCE 2 https://docs.example/api\nPLAN: READY")
        sys.exit()
    (root / "spec.md").write_text''' % edit).replace('    print("PLAN: READY")', r'''
    if "Revise only" in prompt:
        (root / "map.md").write_text("# Map: f\nAPI fact\n")
    print("PLAN: READY")''').replace('    print("PLAN-REVIEW: PASS")', '''
    body = Path(".feature-flow/state/draft/f/map.md").read_text()
    if "docs.example" in body:
        assert "CHECK 10 FAIL PRIVATE" in sys.stdin.read()
        print(%r)
    elif "API fact" in body:
        print(%r)
    else:
        print(%r)''' % (report(final) + "\nPLAN-REVIEW: " + ("FAIL" if final else "PASS"),
                         report([10]) + "\nPLAN-REVIEW: FAIL", report([10, 17]) + "\nPLAN-REVIEW: FAIL"))
        self.fx.script.write_text(script + FAKE)

    def test_independent_review_and_human_gate(self):
        self.scenario()
        result = self.request(10)
        self.assertEqual(result["status"], "approval_required")
        self.assertEqual(result["execution_policy"]["FLOW_PLAN_DOCS_FIX"], "1")
        self.assertNotIn("PRIVATE", json.dumps(result))
        saved = result["plan_revision"]["docs_fix"]
        archive = json.loads(self.fx.repo.path(saved["evidence"]).read_text())
        self.assertEqual(archive["review"]["remaining"], [10])
        self.assertNotIn("docs.example", archive["files"]["map.md"])
        receipt = json.loads(self.fx.repo.path(".feature-flow/state/reviewed-f.json").read_text())
        self.assertEqual(receipt["corrected"], [10])
        self.assertNotEqual(receipt["digest"], saved["previous_digest"])
        self.assertTrue(result["approval_digest"])

    def test_final_rejection_is_terminal(self):
        self.scenario(final=[10])
        result = self.request(12)
        self.assertIn("docs_fix", result["plan_revision"])
        self.assertFalse(result.get("approval_digest"))
        self.assertEqual(result["terminal_reason"], "plan_review_failed")
        self.assertFalse(self.fx.repo.path(".feature-flow/state/reviewed-f.json").exists())

    def test_proposal_cannot_change_ticket(self):
        self.scenario(edit='(root / "tasks/01-a.md").write_text("changed")')
        result = self.request(12)
        self.assertFalse(result.get("approval_digest"))
        self.assertNotIn("docs.example", self.fx.repo.path(".feature-flow/state/draft/f/map.md").read_text())

    def test_disabled(self):
        self.scenario(enabled="0")
        self.assertNotIn("docs_fix", self.request(12)["plan_revision"])
