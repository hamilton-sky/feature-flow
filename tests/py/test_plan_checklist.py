"""Replay the two Baatra review passes with synthetic evidence and real draft receipts."""

import json
import unittest

from test_drive import FAKE
import test_run_planning as planning
from test_run_planning import PREPARE
from feature_flow.commands import plan_checklist as checklist


def report(failed=()):
    return "\n".join("CHECK %02d %s PRIVATE evidence for %d" % (n, "FAIL" if n in failed else "PASS", n)
                     for n in range(1, 19))


class Decisions(unittest.TestCase):
    def test_baatra_second_review_cannot_erase_new_findings(self):
        first = checklist.parse(report([5]), "fail")
        second = checklist.parse(report([3, 10, 12, 17, 18]), "fail", first["checks"])
        self.assertEqual(second["corrected"], [5])
        self.assertEqual(second["new"], [3, 10, 12, 17, 18])
        self.assertFalse(checklist.complete(json.loads(json.dumps(second["checks"]))))
        third = checklist.parse(report([5, 12]), "fail", first["checks"])
        self.assertEqual(third["remaining"], [5])

    def test_missing_duplicate_unsupported_and_inconsistent_decisions(self):
        for malformed in (report().split("\n", 1)[1], report() + "\nCHECK 05 PASS repeated",
                          report().replace("01 PASS", "01 NA"), report().replace("01 PASS", "01 MAYBE"),
                          report([2]), report().replace("02 PASS", "19 PASS")):
            with self.assertRaises(ValueError):
                checklist.parse(malformed, "done")
        with self.assertRaises(ValueError):
            checklist.parse(report(), "fail")
        with self.assertRaises(ValueError):
            checklist.parse(report().replace("17 PASS", "17 NA"), "done", required={17, 18})
        with self.assertRaises(ValueError):
            checklist.parse(report().replace("18 PASS", "18 NA"), "done", checklist.parse(report([18]), "fail")["checks"])


class LiveRows(unittest.TestCase):
    def test_rows_inside_a_closed_fence_never_count(self):
        for mark in ("```", "~~~"):
            text = "Example only:\n%s\n%s\n%s\nPLAN-REVIEW: PASS" % (mark, report(), mark)
            with self.assertRaisesRegex(ValueError, "incomplete checklist"):
                checklist.parse(text, "done")

    def test_a_live_checklist_with_a_fenced_example_is_ok(self):
        text = "```\nCHECK 01 FAIL example\n```\n" + report()
        self.assertEqual(sorted(checklist.parse(text, "done")["checks"]), list(range(1, 19)))

    def test_fenced_malformed_example_row_is_ignored(self):
        text = "```\nCHECK 99 MAYBE nothing\n```\n" + report()
        self.assertEqual(len(checklist.parse(text, "done")["checks"]), 18)

    def test_identical_duplicate_rows_are_one_decision(self):
        row = "CHECK 05 PASS PRIVATE evidence for 5"
        self.assertEqual(len(checklist.parse(report() + "\n" + row, "done")["checks"]), 18)

    def test_contradictory_rows_are_rejected(self):
        for extra in ("CHECK 05 FAIL PRIVATE evidence for 5", "CHECK 05 PASS other evidence"):
            with self.assertRaises(ValueError):
                checklist.parse(report() + "\n" + extra, "done")

    def test_mixed_fenced_and_live_rows_use_only_the_live_ones(self):
        live = report([3]).splitlines()
        text = "\n".join(live[:9] + ["```", "CHECK 03 PASS pasted"] + ["```"] + live[9:])
        got = checklist.parse(text, "fail")
        self.assertEqual(got["new"], [3])


class Receipts(unittest.TestCase):
    setUp = planning.HeadlessPlanning.setUp
    request = planning.HeadlessPlanning.request

    def test_revision_preserves_prior_findings_and_rechecks_receipt(self):
        self.fx.extra.update(FLOW_PLAN_CHECKLIST="1", FLOW_PLAN_REVISIONS="1")
        script = PREPARE.replace('    print("PLAN: READY")', r'''
    if "Revise only" in sys.stdin.read():
        (root / "spec.md").write_text("# Revised\nMode: feature\n")
    print("PLAN: READY")''').replace('    print("PLAN-REVIEW: PASS")', '''
    prompt = sys.stdin.read()
    assert "CHECK 01 PASS" in prompt
    if "Revised" in Path(".feature-flow/state/draft/f/spec.md").read_text():
        assert "CHECK 05 FAIL PRIVATE" in prompt
        print(%r)
    else:
        print(%r)''' % (report() + "\nPLAN-REVIEW: PASS", report([5]) + "\nPLAN-REVIEW: FAIL"))
        self.fx.script.write_text(script + FAKE)
        first = self.request(10)
        self.assertNotIn("PRIVATE", json.dumps(first))
        self.assertEqual(first["execution_policy"]["FLOW_PLAN_CHECKLIST"], "1")
        saved = self.fx.repo.path(".feature-flow/state/reviewed-f.json")
        receipt = json.loads(saved.read_text())
        self.assertTrue(checklist.complete(receipt["checks"]))
        self.assertEqual(receipt["corrected"], [5])
        del receipt["checks"]["5"]
        saved.write_text(json.dumps(receipt))
        self.assertEqual(self.request(12, "--approve", first["approval_digest"])["status"], "planning_required")

    def test_bare_pass_cannot_skip_review(self):
        self.fx.extra.update(FLOW_PLAN_CHECKLIST="1", FLOW_PLAN_REVISIONS="1")
        result = self.request(12)
        self.assertNotIn("plan_revision", result)
        self.assertFalse(result.get("approval_digest"))
        self.assertEqual(json.loads(self.fx.repo.path(result["review_findings"]).read_text())["checklist_error"],
                         "incomplete checklist")
