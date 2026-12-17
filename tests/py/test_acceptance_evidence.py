"""Pre-build evidence must distinguish a product failure from a failed test command."""
import sys
import unittest

from helpers import ROOT

sys.path.insert(0, str(ROOT))
from feature_flow.verify import acceptance, checks


class AcceptanceProof(unittest.TestCase):
    def test_only_supported_failures_advance(self):
        for text in ("", "not found", "Traceback (most recent call last):\nSyntaxError: bad test",
                     "ImportError: module not found", "Ran 0 tests in 0s\nOK",
                     "AssertionError\nRan 2 tests in 0.3s\nFAILED (failures=1)",
                     "AssertionError\nRan 2 tests in 0.3s\nFAILED (failures=1, skipped=1)",
                     "E   assert 3 == 2\n1 failed, 1 passed in 0.1s",
                     "E   ValueError: malformed test\n1 failed in 0.1s"):
            with self.subTest(text=text):
                self.assertTrue(acceptance.initial_problem(checks.Result(1, text), ""))
        for text in ("Traceback (most recent call last):\nAssertionError: empty CSV",
                     "AssertionError: no header\nRan 1 test in 0.2s\nFAILED (failures=1)",
                     "E   assert 'a' == 'b'\n=== 1 failed in 0.01s ==="):
            with self.subTest(text=text):
                result = checks.Result(1, text)
                self.assertFalse(acceptance.initial_problem(result, ""))
                result.timed_out = True
                self.assertIn("timed out", acceptance.initial_problem(result, ""))

    def test_final_requires_positive_evidence_and_rejects_masked_failures(self):
        def problem(text):
            return acceptance.report_problem(checks.Result(0, text), "", before=False)
        for output in ("", "0 passing (1ms)", "1 failed in 0.03s", "Ran 1 test in 0.02s\nFAILED (failures=1)",
                       "Ran 1 test in 0.02s\nOK (expected failures=1)", "1 passed, 1 failed in 0.03s"):
            self.assertTrue(problem(output), output)
        for output in ("ERROR Expected validation failure\nRan 1 test in 0.02s\nOK", "1 passed in 0.03s",
                       "FLOW-ACCEPTANCE: PASS"):
            self.assertFalse(problem(output), output)

    def test_missing_product_must_be_declared(self):
        result = checks.Result(1, "Traceback (most recent call last):\nModuleNotFoundError: No module named 'csv_export'")
        self.assertTrue(acceptance.initial_problem(result, ""))
        self.assertTrue(acceptance.initial_problem(result, "Acceptance missing: csv"))
        self.assertFalse(acceptance.initial_problem(result, "Acceptance missing: csv_export"))

    def test_declared_criteria_need_exactly_one_complete_report(self):
        commands = "Acceptance criteria: export, empty\nAcceptance existing: filters\n"
        proof = 'FLOW-ACCEPTANCE {"passed":["filters"],"failed":["empty","export"]}'
        self.assertFalse(acceptance.initial_problem(checks.Result(1, proof), commands))
        for wrong in [proof + "\nRuntimeError: failed setup", "Ran 0 tests in 0s\n" + proof,
                      "1 failed, 1 skipped in 1.2s\n" + proof, proof + "\n" + proof,
                      proof.replace('"empty",', ''), proof.replace("empty", "unknown"),
                      proof.replace("filters", "export"), proof.replace("filters", "filters\",\"filters"),
                      proof.replace('{"passed"', '{"passed":[],"passed"'), "FLOW-ACCEPTANCE {}", "FLOW-ACCEPTANCE null"]:
            self.assertTrue(acceptance.initial_problem(checks.Result(1, wrong), commands))
        self.assertTrue(acceptance.initial_problem(checks.Result(0, proof), commands))
        self.assertTrue(acceptance.report_problem(checks.Result(0, proof), commands, before=False))
        final = 'FLOW-ACCEPTANCE {"passed":["filters","export","empty"],"failed":[]}'
        self.assertFalse(acceptance.report_problem(checks.Result(0, final), commands, before=False))
        for broken in ("Ran 0 tests in 0s", "SyntaxError: bad setup", "1 passed, 1 skipped in 0.1s"):
            self.assertTrue(acceptance.report_problem(checks.Result(0, broken + "\n" + final), commands, before=False))
