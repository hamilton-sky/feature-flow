import json
import sys
import unittest

from helpers import ROOT
sys.path.insert(0, str(ROOT))
from feature_flow.verify import execution


class VerificationExecution(unittest.TestCase):
    def test_required_checks_cannot_count_skips_or_duplicate_tap_points(self):
        for summary in ("TAP version 13\nok 1\nok 2 # SKIP external service\n1..2",
                        "TAP version 13\nok 1\nnot ok 2 # TODO\n1..2",
                        "TAP version 13\nok 1\nok 1\n1..2",
                        "ℹ tests 2\nℹ pass 1\nℹ fail 0\nℹ cancelled 0\nℹ skipped 1\nℹ todo 0",
                        'FLOW-VERIFICATION {"status":"passed","failure_type":null,'
                        '"executed":1,"passed":1,"failed":0,"skipped":1,"errors":0}'):
            with self.subTest(summary=summary):
                self.assertTrue(execution.problem_lines(summary.splitlines(), required=True))

    def test_failed_python_tests_cannot_be_overridden_by_a_passing_wrapper(self):
        report = 'FLOW-VERIFICATION {"status":"passed","failure_type":null,' \
                 '"executed":1,"passed":1,"failed":0,"skipped":0,"errors":0}'
        for summary in ("Ran 1 test in 0.1s\n\nFAILED (failures=1)", "Ran 1 test in 0.1s\nFAILED (errors=1)",
                        "===== 1 failed in 0.02s =====", "1 failed, 1 passed in 0.02s"):
            with self.subTest(summary=summary):
                self.assertIn("conflict", execution.problem_lines((summary + "\n" + report).splitlines(), required=True))
        for summary in ("Ran 1 test in 0.1s\n\nOK", "1 passed in 0.02s"):
            self.assertFalse(execution.problem_lines((summary + "\n" + report).splitlines(), required=True))

    def test_known_empty_or_all_skipped_runner_summaries(self):
        for output in (
            "Ran 0 tests in 0.000s\n\nOK\n",
            "ℹ tests 0\nℹ suites 0\nℹ pass 0\nℹ fail 0\nℹ skipped 0\n",
            "ℹ tests 2\nℹ pass 0\nℹ fail 0\nℹ skipped 2\n",
            "Ran 2 tests in 0.001s\n\nOK (skipped=2)\n",
            "================ no tests ran in 0.03s ================\n",
            "1 skipped, 3 deselected in 0.03s\n",
            "1..0 # SKIP no tests selected\n",
            "TAP version 13\n1..2\nok 1 - offline # SKIP\nok 2 - missing fixture # skip unavailable\n",
            "ok 1 - offline # SKIP network unavailable\n1..1\n",
        ):
            with self.subTest(output=output):
                self.assertIn("no checks executed", execution.problem(output))

    def test_generic_commands_and_partial_execution_can_pass(self):
        for output in ("", "skipped copying the existing file\n", "1..0\n",
                       "Ran 2 tests in 0.001s\n\nOK (skipped=1)\n", "1 passed, 1 skipped in 0.03s\n",
                       "TAP version 13\nok 1 - available\nok 2 - offline # SKIP\n1..2\n"):
            with self.subTest(output=output):
                self.assertEqual(execution.problem(output), "")

    def test_required_execution_evidence_for_success(self):
        self.assertIn("execution evidence is missing",
                      execution.problem_lines(["Finished successfully"], required=True))
        for output in (
            "ℹ tests 1\nℹ pass 1\nℹ fail 0\nℹ cancelled 0\nℹ skipped 0\nℹ todo 0",
            "TAP version 13\nok 1\n1..1",
            'FLOW-VERIFICATION {"status":"passed","failure_type":null,'
            '"executed":1,"passed":1,"failed":0,"skipped":0,"errors":0}',
        ):
            with self.subTest(output=output):
                self.assertEqual(execution.problem_lines(output.splitlines(), required=True), "")

    def test_node_failures_cannot_be_overridden_by_a_passing_wrapper(self):
        lines = ["ℹ tests 1", "ℹ pass 0", "ℹ fail 1", "ℹ skipped 0", "ℹ cancelled 0", "ℹ todo 0"]
        self.assertIn("exit status", execution.problem_lines(lines))
        report = dict(status="passed", failure_type=None, executed=1, passed=1, failed=0, skipped=0, errors=0)
        self.assertIn("conflict", execution.problem_lines(lines + ["FLOW-VERIFICATION " + json.dumps(report)],
                                                          required=True))
        self.assertIn("ambiguous", execution.problem_lines(lines + lines, required=True))

    def test_structured_evidence_must_agree_with_zero_execution_summaries(self):
        report = dict(status="passed", failure_type=None, executed=1, passed=1, failed=0, skipped=1, errors=0)
        line = "FLOW-VERIFICATION " + json.dumps(report)
        self.assertEqual(execution.problem(line), "")
        for summary in ("1 skipped in 0.03s", "TAP version 13\nok 1 # SKIP\n1..1"):
            self.assertIn("counts conflict", execution.problem(summary + "\n" + line))
        self.assertIn("consistent result counts", execution.problem(line + "\n" + line))
        report["executed"] = 0
        self.assertIn("consistent result counts", execution.problem("FLOW-VERIFICATION " + json.dumps(report)))

    def test_tap_result_must_match_command_exit_and_structured_counts(self):
        failing = "TAP version 13\nnot ok 1\n1..1"
        passing = "TAP version 13\nok 1\n1..1"
        self.assertIn("exit status", execution.problem(failing))
        self.assertEqual(execution.problem(failing, success=False), "")
        self.assertIn("exit status", execution.problem(passing, success=False))
        report = ('FLOW-VERIFICATION {"status":"passed","failure_type":null,'
                  '"executed":1,"passed":1,"failed":0,"skipped":0,"errors":0}')
        self.assertIn("counts conflict", execution.problem(failing + "\n" + report))
        self.assertEqual(execution.problem(passing + "\n" + report), "")
        self.assertIn("incomplete TAP", execution.problem("TAP version 13\nok 1\n1..2"))
        self.assertIn("incomplete TAP", execution.problem(passing + "\nBail out!"))
