import json
import unittest

from feature_flow.verify import execution


class VerificationExecution(unittest.TestCase):
    def test_known_empty_or_all_skipped_runner_summaries(self):
        for output in (
            "Ran 0 tests in 0.000s\n\nOK\n",
            "Ran 2 tests in 0.001s\n\nOK (skipped=2)\n",
            "================ no tests ran in 0.03s ================\n",
            "1 skipped, 3 deselected in 0.03s\n",
        ):
            with self.subTest(output=output):
                self.assertIn("no checks executed", execution.problem(output))

    def test_generic_commands_and_partial_execution_can_pass(self):
        for output in ("", "skipped copying the existing file\n",
                       "Ran 2 tests in 0.001s\n\nOK (skipped=1)\n", "1 passed, 1 skipped in 0.03s\n"):
            with self.subTest(output=output):
                self.assertEqual(execution.problem(output), "")

    def test_structured_evidence_has_priority_but_must_be_consistent(self):
        report = dict(status="passed", failure_type=None, executed=1, passed=1, failed=0, skipped=1, errors=0)
        line = "FLOW-VERIFICATION " + json.dumps(report)
        self.assertEqual(execution.problem("1 skipped in 0.03s\n" + line), "")
        self.assertIn("consistent result counts", execution.problem(line + "\n" + line))
        report["executed"] = 0
        self.assertIn("consistent result counts", execution.problem("FLOW-VERIFICATION " + json.dumps(report)))
