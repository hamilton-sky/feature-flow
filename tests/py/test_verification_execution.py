import json
import sys
import unittest

from helpers import ROOT
sys.path.insert(0, str(ROOT))
from skywrights.verify import execution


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
            "Ran 1 test in 0.001s\n\nOK (expected failures=1)\n",
            "Ran 2 tests in 0.001s\n\nOK (skipped=1, expected failures=1)\n",
            "1 xfailed in 0.03s\n",
            "======= 1 skipped, 2 xfailed in 0.03s =======\n",
            "1..0 # SKIP no tests selected\n",
            "TAP version 13\n1..2\nok 1 - offline # SKIP\nok 2 - missing fixture # skip unavailable\n",
            "ok 1 - offline # SKIP network unavailable\n1..1\n",
        ):
            with self.subTest(output=output):
                self.assertIn("no checks executed", execution.problem(output))

    def test_generic_commands_and_partial_execution_can_pass(self):
        for output in ("", "skipped copying the existing file\n", "1..0\n",
                       "Ran 2 tests in 0.001s\n\nOK (skipped=1)\n", "1 passed, 1 skipped in 0.03s\n",
                       "Ran 2 tests in 0.001s\n\nOK (expected failures=1)\n", "1 passed, 1 xfailed in 0.03s\n",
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


class NegativeEvidenceWithZeroExit(unittest.TestCase):
    """A flush-left, whole-line pytest or unittest summary is live evidence. Indented, quoted or
    mid-line text that merely looks like one is not."""

    FAILING = ("1 failed, 1 passed in 0.27s", "===== 1 failed, 1 passed in 0.27s =====",
               "Ran 2 tests in 0.21s\n\nFAILED (failures=1)", "Ran 2 tests in 0.21s\nFAILED (errors=1)")

    def test_a_failing_python_summary_contradicts_a_zero_exit_without_structured_proof(self):
        for output in self.FAILING:
            for required in (False, True):
                with self.subTest(output=output, required=required):
                    issue = execution.problem_lines(("noise\n" + output + "\n").splitlines(), required=required)
                    self.assertIn("exit", issue)
                    self.assertIn("failure", issue)

    def test_the_same_summary_is_consistent_with_a_nonzero_exit(self):
        for output in self.FAILING:
            with self.subTest(output=output):
                self.assertEqual(execution.problem_lines(output.splitlines(), success=False), "")

    def test_mixed_runner_output_keeps_the_failure(self):
        output = "Ran 1 test in 0.1s\n\nOK\n1 failed, 3 passed in 0.5s\n"
        self.assertTrue(execution.problem(output))

    def test_quoted_or_indented_examples_do_not_count(self):
        for output in ("  1 failed, 1 passed in 0.27s", "> 1 failed in 0.27s", "saw '1 failed in 0.27s' earlier",
                       "Ran 2 tests in 0.21s\n  FAILED (failures=1)", "FAILED (failures=1) with no Ran line",
                       "Ran 1 test in 0.1s\nsome output\nFAILED (failures=1)"):
            with self.subTest(output=output):
                self.assertEqual(execution.problem(output), "")

    def test_a_plain_green_summary_alone_never_satisfies_a_required_check(self):
        for output in ("2 passed in 0.10s", "Ran 2 tests in 0.21s\n\nOK"):
            with self.subTest(output=output):
                self.assertEqual(execution.problem(output), "")
                self.assertIn("evidence is missing", execution.problem_lines(output.splitlines(), required=True))

    def test_an_intentional_red_replay_is_still_recognised(self):
        evidence, issue = execution.replay_lines(["1 failed, 1 passed in 0.27s"], success=False, required=True)
        self.assertEqual(issue, "")
        tap = "TAP version 13\nnot ok 1\n1..1".splitlines()
        self.assertEqual(execution.replay_lines(tap, success=False, required=True), (True, ""))

    def test_a_large_streaming_log_is_read_line_by_line(self):
        def log():
            for n in range(200000):
                yield "progress line %d" % n
            yield "1 failed, 5 passed in 12.00s"
        self.assertIn("failure", execution.problem_lines(log(), success=True))
