"""Pre-build evidence must distinguish a product failure from a failed test command."""
import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

from helpers import ROOT

sys.path.insert(0, str(ROOT))
from feature_flow.verify import acceptance, checks, execution
from feature_flow.conductor.phases import test as tester


class AcceptanceProof(unittest.TestCase):
    def test_named_ui_poll_needs_a_corroborated_product_assertion(self):
        commands = "Acceptance criteria: active, idle"
        count = 'FAILED  active | clear filters\n        the clear control is present\n\n        0 !== 1\n'
        wait = 'FAILED  idle | shows one control; then hides it\n        timed out waiting for the control to appear\n'
        summary = 'FLOW-VERIFICATION {"status":"failed","failure_type":"product","executed":2,"passed":0,"failed":2,"skipped":0,"errors":0}\n'
        ids = 'FLOW-ACCEPTANCE {"passed":[],"failed":["active","idle"]}'
        text = count + wait + summary + ids
        result = checks.Result(1, text)
        self.assertFalse(acceptance.initial_problem(result, commands))
        self.assertFalse(acceptance.initial_problem(checks.Result(1, wait + count + summary + ids), commands))
        self.assertTrue(acceptance.initial_problem(result, commands, repair=True))
        self.assertTrue(acceptance.initial_problem(result, ""))
        self.assertTrue(acceptance.report_problem(checks.Result(0, text), commands, before=False))
        self.assertTrue(execution.problem(text, success=False))
        for bad in (wait + summary + ids, text.replace(summary, ""), text.replace(ids, ""),
                    text.replace("FAILED  idle", "FAILED  other"), text.replace("FAILED  active", "FAILED  other"),
                    text.replace("0 !== 1", "1 !== 2"), text.replace("clear control", "clear button"),
                    text.replace("one control", "one result"), text.replace("product", "harness"),
                    text.replace('"skipped":0', '"skipped":1'), text.replace('"idle"]', '"other"]'),
                    text.replace("control to appear", "service to appear"),
                    text.replace("        timed out", "timed out"),
                    text.replace("        timed out", "        TimeoutError: timed out")):
            with self.subTest(bad=bad):
                self.assertTrue(acceptance.initial_problem(checks.Result(1, bad), commands))
        for error in ("timed out waiting for startup", "Error: ECONNREFUSED", "HTTP 503",
                      "timed out waiting for the control to appear", "TimeoutError: page.goto"):
            with self.subTest(error=error):
                self.assertTrue(acceptance.initial_problem(checks.Result(1, text + "\n" + error), commands))
        for flag in ("timed_out", "output_truncated"):
            incomplete = checks.Result(1, text)
            setattr(incomplete, flag, True)
            self.assertTrue(acceptance.initial_problem(incomplete, commands))

    def test_named_acceptance_cannot_override_conflicting_node_output(self):
        commands = "Acceptance criteria: login"
        passed = "ℹ tests 1\nℹ pass 1\nℹ fail 0\nℹ cancelled 0\nℹ skipped 0\nℹ todo 0\n"
        failed = passed.replace("pass 1\nℹ fail 0", "pass 0\nℹ fail 1")
        red = 'FLOW-ACCEPTANCE {"passed":[],"failed":["login"]}'
        green = 'FLOW-ACCEPTANCE {"passed":["login"],"failed":[]}'
        self.assertFalse(acceptance.initial_problem(checks.Result(1, failed + red), commands))
        self.assertTrue(acceptance.initial_problem(checks.Result(1, passed + red), commands))
        self.assertTrue(acceptance.report_problem(checks.Result(0, failed + green), commands, before=False))
        self.assertFalse(acceptance.report_problem(checks.Result(0, passed + green), commands, before=False))
        assertion = "AssertionError [ERR_ASSERTION]: Expected values to be strictly equal:\n"
        self.assertTrue(acceptance.report_problem(checks.Result(0, assertion + green), commands, before=False))

    def test_named_harness_errors_have_sanitized_diagnostics(self):
        output = ('The operation was aborted due to timeout: private detail\n'
                  'FLOW-ACCEPTANCE {"passed":[],"failed":[],"errors":["startup","private detail"]}')
        commands = "Acceptance criteria: export"
        for code in (0, 1, 2):
            problem = acceptance.initial_problem(checks.Result(code, output), commands)
            self.assertIn("timed out during application startup", problem)
            self.assertNotIn("private detail", problem)
        self.assertIn("timed out during application startup",
                      acceptance.report_problem(checks.Result(0, output), commands, before=False))
        green = 'FLOW-ACCEPTANCE {"passed":["export"],"failed":[],"errors":[]}'
        self.assertFalse(acceptance.report_problem(checks.Result(0, green), commands, before=False))

    def test_private_attempt_log_preserves_head_and_tail_with_restricted_permissions(self):
        with TemporaryDirectory(dir=Path.cwd()) as folder, patch.object(
                tester.state, "STATE_DIR", Path(folder).relative_to(Path.cwd())):
            path = Path(tester._attempt_log("initial failure\n" + "x" * 9000 + "\nlast line"))
            text = path.read_text(encoding="utf-8")
            self.assertTrue(text.startswith("initial failure"))
            self.assertTrue(text.endswith("last line"))
            self.assertIn("output omitted", text)
            self.assertEqual(path.parent.name, "acceptance-attempts")
            if sys.platform != "win32":
                self.assertEqual(path.stat().st_mode & 0o077, 0)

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
        self.assertIn("import failed", acceptance.initial_problem(result, "Acceptance missing: csv_export", repair=True))

    def test_generic_verification_reports_prove_both_phases(self):
        red = ('FLOW-VERIFICATION {"status":"failed","failure_type":"product",'
               '"executed":8,"passed":0,"failed":8,"skipped":0,"errors":0}')
        green = ('FLOW-VERIFICATION {"status":"passed","failure_type":null,'
                 '"executed":8,"passed":8,"failed":0,"skipped":0,"errors":0}')
        self.assertFalse(acceptance.initial_problem(checks.Result(1, red), ""))
        self.assertFalse(acceptance.report_problem(checks.Result(0, green), "", before=False))
        for bad in (red.replace('"product"', '"harness"'), red.replace('"executed":8', '"executed":9'),
                    red.replace('"passed":0', '"passed":false'), red.replace('"skipped":0', '"skipped":1'),
                    red.replace('"errors":0', '"errors":1'), red.replace('"errors":0', '"errors":0,"errors":0'),
                    red.replace('"executed":8', '"executed":0').replace('"failed":8', '"failed":0'),
                    red + "\n" + red, red + "\nFLOW-ACCEPTANCE: PASS", green):
            self.assertTrue(acceptance.initial_problem(checks.Result(1, bad), ""), bad)
        for bad in (red, green + "\nFLOW-ACCEPTANCE: FAIL", green + "\n1 passing, 1 failing",
                    green + '\nFLOW-ACCEPTANCE {"passed":[],"failed":["old"]}',
                    green.replace('"executed":8', '"executed":0').replace('"passed":8', '"passed":0')):
            self.assertTrue(acceptance.report_problem(checks.Result(0, bad), "", before=False), bad)
        self.assertTrue(acceptance.initial_problem(checks.Result(0, red), ""))
        self.assertTrue(acceptance.report_problem(checks.Result(1, green), "", before=False))
        for summary in ("Ran 8 tests in 0.3s\nOK", "8 passed in 0.13s",
                        "8 failed, 1 passed in 0.3s", "8 failed, 1 xfailed in 0.3s",
                        "Ran 7 tests in 0.3s\nFAILED (failures=7)", "7 failed in 0.3s"):
            result = checks.Result(1, summary + "\n" + red)
            self.assertTrue(acceptance.initial_problem(result, ""), summary)
        for summary in ("=== 1 error during collection ===", "ERROR: No tests found", "TAP version 13\n1..0",
                        "7 passed in 0.3s", "[city-search] AssertionError: GET / returned HTTP 500"):
            result = checks.Result(0, summary + "\n" + green)
            self.assertTrue(acceptance.report_problem(result, "", before=False), summary)
        for summary in ("8 passed in 0.3s", "Ran 8 tests in 0.3s\nOK",
                        "expect HTTP 500 for malformed payload"):
            result = checks.Result(0, summary + "\n" + green)
            self.assertFalse(acceptance.report_problem(result, "", before=False), summary)

    def test_contradictions_override_both_named_and_generic_evidence(self):
        for before in (True, False):
            counts = ('"status":"failed","failure_type":"product","passed":0,"failed":1' if before else
                      '"status":"passed","failure_type":null,"passed":1,"failed":0')
            report = 'FLOW-VERIFICATION {' + counts + ',"executed":1,"skipped":0,"errors":0}'
            named = ('FLOW-ACCEPTANCE {"passed":[],"failed":["search"]}' if before else
                     'FLOW-ACCEPTANCE {"passed":["search"],"failed":[]}')
            for commands, text in (("", report), ("Acceptance criteria: search", report + "\n" + named)):
                def problem(output):
                    result = checks.Result(int(before), output)
                    if before:
                        return acceptance.initial_problem(result, commands)
                    return acceptance.report_problem(result, commands, before=False)

                self.assertFalse(problem(text))
                for error in ("GET /api/search 500 Internal Server Error", "Error: Cannot find module 'runtime'",
                              "Error: listen EADDRINUSE: address already in use",
                              "The operation was aborted due to timeout", "Error: No tests found",
                              "1 test skipped", "Error: connect ECONNREFUSED 127.0.0.1:4010",
                              "Error: page.goto: net::ERR_CONNECTION_REFUSED", "HTTP/1.1 503 Unavailable"):
                    with self.subTest(before=before, commands=commands, error=error):
                        self.assertTrue(problem(error + "\n" + text))
                if not before:
                    self.assertFalse(problem("asserted injected 503, retry recovered\n" + text))

    def test_generic_and_named_evidence_work_together(self):
        red = ('FLOW-VERIFICATION {"status":"failed","failure_type":"product",'
               '"executed":2,"passed":1,"failed":1,"skipped":0,"errors":0}')
        criteria = '\nFLOW-ACCEPTANCE {"passed":["filters"],"failed":["export"]}'
        commands = "Acceptance criteria: export\nAcceptance existing: filters"
        self.assertFalse(acceptance.initial_problem(checks.Result(1, red + criteria), commands))
        self.assertTrue(acceptance.initial_problem(checks.Result(1, red), commands))
        self.assertTrue(acceptance.initial_problem(checks.Result(1, red + criteria), ""))

    def test_passing_child_output_requires_explicit_boundary_and_exact_outer_evidence(self):
        commands = "Acceptance criteria: export\nAcceptance existing: filters"
        child = "Ran 1 test in 0.02s\nOK"
        frame = "FLOW-VERIFICATION-CHILD " + json.dumps({"exit": 0, "output": child})
        red = ('FLOW-VERIFICATION {"status":"failed","failure_type":"product","executed":2,'
               '"passed":1,"failed":1,"skipped":0,"errors":0}\n'
               'FLOW-ACCEPTANCE {"passed":["filters"],"failed":["export"]}')

        def problem(output, code=1, plan=commands):
            return acceptance.initial_problem(checks.Result(code, output), plan)

        self.assertTrue(problem(child + "\n" + red))
        self.assertFalse(problem(frame + "\n" + red))
        tap = "FLOW-VERIFICATION-CHILD " + json.dumps({"exit": 0, "output": "TAP version 13\n1..1\nok 1"})
        self.assertFalse(problem(tap + "\n" + red))
        for outer in (red.replace('"export"', '"unknown"'), red.replace('["export"]', '[]'),
                      red.replace('"executed":2', '"executed":3').replace('"passed":1', '"passed":2'),
                      red.replace('"skipped":0', '"skipped":1'), red.replace('"errors":0', '"errors":1'),
                      red.replace('"failed"', '"passed"', 1), red.splitlines()[0], red.splitlines()[1],
                      child + "\n" + red, "GET /export 503 Unavailable\n" + red,
                      "1 failed in 0.1s\n1 failed in 0.2s\n" + red):
            with self.subTest(outer=outer):
                self.assertTrue(problem(frame + "\n" + outer))
        for output, exit_code in ((child, 1), ("Ran 0 tests in 0.02s\nOK", 0),
                                  ("1 passed, 1 skipped in 0.08s", 0), ("Cannot find module package\n" + child, 0),
                                  ("GET /export 503 Unavailable\n" + child, 0), ("1 failed in 0.1s", 0),
                                  ("TAP version 13\n1..2\nok 1\nok 2 # SKIP flaky", 0),
                                  ("TAP version 13\n1..1\nnot ok 1", 0), (frame, 0)):
            nested = "FLOW-VERIFICATION-CHILD " + json.dumps({"exit": exit_code, "output": output})
            self.assertTrue(problem(nested + "\n" + red))
        for malformed in ('FLOW-VERIFICATION-CHILD {}', 'FLOW-VERIFICATION-CHILD {"exit":0,"exit":1,"output":""}',
                          'FLOW-VERIFICATION-CHILD: ' + child):
            self.assertTrue(problem(malformed + "\n" + red))
        self.assertTrue(problem(frame + "\n" + red, code=0))
        self.assertTrue(problem(frame + "\n" + red, plan=""))

    def test_nested_final_result_cannot_hide_failed_or_truncated_children(self):
        commands = "Acceptance criteria: export"
        green = ('FLOW-VERIFICATION {"status":"passed","failure_type":null,"executed":1,'
                 '"passed":1,"failed":0,"skipped":0,"errors":0}\n'
                 'FLOW-ACCEPTANCE {"passed":["export"],"failed":[]}')
        child = "FLOW-VERIFICATION-CHILD " + json.dumps({"exit": 0, "output": "1 passed in 0.1s"})
        self.assertTrue(execution.problem(child + "\n" + green))
        closed = checks.Result(0, child + "\n" + green)
        self.assertFalse(acceptance.report_problem(closed, commands, before=False))
        closed.output_truncated = True
        self.assertIn("truncated", acceptance.report_problem(closed, commands, before=False))
        detail = "private-prompt-or-token"
        failed = "FLOW-VERIFICATION-CHILD " + json.dumps({"exit": 2, "output": detail})
        result = checks.Result(0, failed + "\n" + green)
        problem = acceptance.report_problem(result, commands, before=False)
        self.assertIn("nested acceptance child", problem)
        self.assertNotIn(detail, problem)
        contradictory = checks.Result(0, child + "\n" + green + "\n1 failed in 0.1s")
        self.assertTrue(acceptance.report_problem(contradictory, commands, before=False))

    def test_reported_pass_cannot_hide_other_outcomes(self):
        for summary in ("1 passing, 1 pending", "1 passing, 1 failing",
                        "  1 passing (5ms)\n  1 pending", "FLOW-ACCEPTANCE: FAIL"):
            output = "FLOW-ACCEPTANCE: PASS\n" + summary
            self.assertTrue(acceptance.report_problem(checks.Result(0, output), "", before=False), output)

    def test_real_red_default_log_rejects_http_500_harness_failures(self):
        archive = ROOT / "docs/benchmarks/0.69.0/baatra/readiness.zip"
        with ZipFile(archive) as evidence:
            output = evidence.read("evidence/red-default.log").decode()
        commands = ("Acceptance criteria: city-search data-city approved-only visual economic "
                    "open-now friday empty-invalid")
        self.assertIn("harness", acceptance.initial_problem(checks.Result(1, output), commands))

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

    def test_runner_failures_and_overlapping_ids_cannot_pass_as_acceptance(self):
        green = ('FLOW-VERIFICATION {"status":"passed","failure_type":null,'
                 '"executed":1,"passed":1,"failed":0,"skipped":0,"errors":0}')
        for summary in ("TAP version 13\nnot ok 1\n1..1",
                        "1 failed in 0.1s\n1 passed in 0.2s",
                        "2 passed in 0.1s\n1 passed in 0.2s"):
            self.assertTrue(acceptance.report_problem(checks.Result(0, summary + "\n" + green),
                                                      "", before=False))
        for criteria in ('{"passed":[],"failed":["a","b"]}', '{"passed":["a"],"failed":["a"]}'):
            red = ('FLOW-VERIFICATION {"status":"failed","failure_type":"product",'
                   '"executed":1,"passed":0,"failed":1,"skipped":0,"errors":0}\n'
                   'FLOW-ACCEPTANCE ' + criteria)
            self.assertTrue(acceptance.initial_problem(checks.Result(1, red), ""))
