"""Interpret a pre-build red run. An arbitrary failed command proves nothing about the product."""

import json
import re

from feature_flow.plan import tickets
from feature_flow.verify import execution

PREFIX = "FLOW-ACCEPTANCE "
VERIFICATION_PREFIX = execution.VERIFICATION_PREFIX
ASSERTION = re.compile(r"^AssertionError(?: \[ERR_ASSERTION\])?(?::.*)?$", re.M)
MISSING = re.compile(r"^ModuleNotFoundError: No module named '([^']+)'$", re.M)
RAN = re.compile(r"^Ran (\d+) tests? in .+$", re.M)
PYTEST = re.compile(r"^=*\s*(\d+) failed in [0-9.]+s(?: \([^)]+\))?\s*=*$")
PASS_MARKER = re.compile(r"^FLOW-ACCEPTANCE: PASS[ \t]*$", re.M)
FAIL_MARKER = re.compile(r"^FLOW-ACCEPTANCE: FAIL[ \t]*$", re.M)
HTTP_ERROR = re.compile(r"\bHTTP(?:/\d(?:\.\d)?| status)?[ \t]+5\d\d\b", re.I)
INCOMPLETE = re.compile(r"\b[1-9]\d* (?:errors?|pending|skipp(?:ed|ing)|xfailed|xpassed)\b", re.I)
FAILURES = re.compile(r"\b[1-9]\d* (?:fail(?:ed|ing|ures?))\b", re.I)
LEGACY_SUMMARY = re.compile(r"^[ \t]*\d+ (?:passing|pending|failing|skipped|errors?)\b.*$", re.M)
PYTEST_SUMMARY = re.compile(r"^=*[ \t]*((?:\d+ [a-zA-Z]+(?:, )?)+) in [\d.]+s", re.M)
COLLECTION_ERROR = re.compile(
    r"^(?:ERROR:|(?:_+[ \t]*)?ERROR collecting\b|=+[ \t]*\d+ errors? (?:during|in) collection\b)", re.M
)


def _names(commands, key):
    return set(tickets.commands_text_value(commands, key).replace(",", " ").split())


def _unique(pairs):
    if len(pairs) != len(dict(pairs)):
        raise ValueError("duplicate result field")
    return dict(pairs)


def _reported_harness_problem(text):
    """Use explicit runner error evidence without copying its diagnostics into reports."""
    for line in text.splitlines():
        prefix, _, payload = line.partition(" ")
        if prefix not in (PREFIX.strip(), VERIFICATION_PREFIX):
            continue
        try:
            report = json.loads(payload, object_pairs_hook=_unique)
        except (ValueError, RecursionError):
            continue
        if not isinstance(report, dict) or not report.get("errors"):
            continue
        errors = report["errors"]
        startup = isinstance(errors, list) and "startup" in errors
        timeout = bool(re.search(r"\b(?:timed out|timeout)\b", text, re.I))
        if startup and timeout:
            return "acceptance harness timed out during application startup. Check the startup command and dependency readiness"
        if startup:
            return "acceptance harness failed during application startup. Check the startup command and dependency readiness"
        if timeout:
            return "acceptance harness timed out. Check service readiness and the test command"
        return "acceptance report contains harness errors. Check setup, dependencies and test discovery"
    return ""


def _broken_run(text, declared):
    """A report cannot turn a known setup, collection or discovery error into a product failure."""
    missing = MISSING.findall(text)
    if set(missing) - declared:
        return True
    errors = re.findall(r"^(?:E[ \t]+)?([A-Za-z_][\w.]*(?:Error|Exception))(?::|$)", text, re.M)
    if errors.count("ModuleNotFoundError") != len(missing):
        return True
    if set(errors) - {"AssertionError", "ModuleNotFoundError"}:
        return True
    return bool(re.search(r"^(?:ERROR[: ]|(?:FAILED|OK) \(.*(?:errors|skipped)=[1-9]|Ran 0 tests? in )", text, re.M)
                or re.search(r"\bin (?:setUp|tearDown)(?:Class|Module)?$|\bno tests ran\b", text, re.M)
                or re.search(r"\b[1-9]\d* (?:errors?|skipped)\b.* in [0-9.]+s", text))


def _final_problem(text, explicit):
    """Only runner summaries and explicit evidence establish final success."""
    if (FAIL_MARKER.search(text) or COLLECTION_ERROR.search(text) or ASSERTION.search(text)
            or any("AssertionError" in line and HTTP_ERROR.search(line) for line in text.splitlines())):
        return True
    if re.search(r"^(?:FAILED\b|OK \(.*(?:expected failures|skipped)=|Ran 0 tests? in |"
                 r"(?:=+ )?no tests ran\b|\s*0 passing\b|(?:E[ \t]+)?\w*(?:Error|Exception):)", text, re.M):
        return True
    summaries = PYTEST_SUMMARY.findall(text)
    if any(re.search(r"\b(?:failed|errors?|skipped|xfailed|xpassed)\b|\b0 passed\b", row) for row in summaries):
        return True
    if any(INCOMPLETE.search(line) or FAILURES.search(line) for line in LEGACY_SUMMARY.findall(text)):
        return True
    if explicit:
        return False
    return not (re.search(r"^Ran [1-9]\d* tests? in [^\n]+\s+OK\s*$", text, re.M)
                or any(re.search(r"\b[1-9]\d* passed\b", row) for row in summaries)
                or re.search(r"^(?:FLOW-ACCEPTANCE: PASS|[ \t]*[1-9]\d* passing\b.*)$", text, re.M))


def _appearance_assertions(text, criteria):
    """Identify only corroborated assertion details in named pre-build case output."""
    lines = text.splitlines()
    missing, waits = set(), {}
    for index, line in enumerate(lines[:-1]):
        case = re.fullmatch(r"FAILED[ \t]+(\S+)[ \t]+\|[ \t]+(.+)", line)
        if not case or case[1] not in criteria:
            continue
        detail = lines[index + 1]
        if not detail.startswith((" ", "\t")):
            continue
        wait = re.fullmatch(r"timed out waiting for (?:the |a )?(control|button|checkbox|link|textbox) to appear",
                            detail.strip())
        if wait and wait[1] in re.findall(r"\w+", case[2]):
            waits[index + 1] = wait[1]
        else:
            # Node assertion output puts the actual and expected counts after an optional blank.
            pos = index + 2
            if pos < len(lines) and not lines[pos].strip():
                pos += 1
            if pos < len(lines) and re.fullmatch(r"[ \t]+0 !== 1", lines[pos]):
                missing.update(re.findall(r"\b(control|button|checkbox|link|textbox)\b", detail))
    return {index for index, kind in waits.items() if kind in missing}


def _verification(text, *, before, criteria=()):
    """Read one generic result and require complete, internally consistent evidence."""
    assertions = _appearance_assertions(text, criteria) if before and criteria else ()
    report, problem = execution.report(text, before=before, assertion_lines=assertions)
    if assertions and report is None and not problem:
        return None, "appearance assertions require a structured product failure"
    if report is None:
        return None, problem
    if report["errors"] or report["skipped"]:
        return None, "FLOW-VERIFICATION reports errors or skipped checks"
    if before:
        if report["status"] != "failed" or report["failure_type"] != "product" or not report["failed"]:
            return None, "FLOW-VERIFICATION must show a product assertion failure before implementation"
    elif (report["status"] != "passed" or report["failure_type"] is not None
          or report["failed"] or not report["passed"]):
        return None, "FLOW-VERIFICATION must show passing checks at completion"
    return report, ""


def _red_summary_conflict(text, mixed):
    if re.search(r"^Ran [1-9]\d* tests? in [^\n]+\s+OK\b", text, re.M):
        return True
    for row in PYTEST_SUMMARY.findall(text):
        if INCOMPLETE.search(row):
            return True
        if re.search(r"\b[1-9]\d* passed\b", row) and (not mixed or not FAILURES.search(row)):
            return True
    for row in LEGACY_SUMMARY.findall(text):
        if INCOMPLETE.search(row):
            return True
    return False


def _summary_count_conflict(text, report):
    """Compare check totals against each recognized runner summary."""
    summaries = []
    for row in PYTEST_SUMMARY.findall(text):
        counts = {key: int(value) for value, key in re.findall(r"(\d+) ([a-zA-Z]+)", row)}
        if {"passed", "failed"} & counts.keys():
            summaries.append((counts.get("passed", 0), counts.get("failed", 0)))
    for total, failed in re.findall(r"^Ran (\d+) tests? in [^\n]+\s+(?:OK$|FAILED \(failures=(\d+)\)$)", text, re.M):
        failures = int(failed or 0)
        summaries.append((int(total) - failures, failures))
    for row in LEGACY_SUMMARY.findall(text):
        counts = {key: int(value) for value, key in re.findall(r"(\d+) (passing|failing)\b", row)}
        if counts:
            summaries.append((counts.get("passing", 0), counts.get("failing", 0)))
    expected = report["passed"], report["failed"]
    return any(summary != expected for summary in summaries)


def _child_problem(child):
    """A child may contribute diagnostics only after a complete, successful run."""
    output = child["output"]
    verification, issue = _verification(output, before=False)
    tap, incomplete = execution.tap_outcomes(output)
    if (child["exit"] != 0 or issue or incomplete or (tap and tap[1]) or _reported_harness_problem(output)
            or _broken_run(output, set()) or HTTP_ERROR.search(output)
            or any(line.startswith(PREFIX) for line in output.splitlines())
            or _final_problem(output, verification or tap)
            or (verification and _summary_count_conflict(output, verification))):
        return "nested acceptance child has a failed, incomplete or contradictory result"
    return ""


def observed(commands):
    """Only called after an exact pre-build match."""
    new = _names(commands, "Acceptance criteria")
    existing = _names(commands, "Acceptance existing")
    return "failed [%s], passed [%s]" % (", ".join(sorted(new)), ", ".join(sorted(existing))) if new else ""


def report_problem(result, commands, *, before, repair=False):
    """Optional explicit outcomes for mixed suites and runners with no standard assertion output."""
    required = _names(commands, "Acceptance criteria")
    existing = _names(commands, "Acceptance existing")
    if getattr(result, "timed_out", False) or getattr(result, "output_truncated", False):
        return "acceptance report incomplete after timeout or truncated output"
    text, children, problem = execution.acceptance_output(result.out)
    if problem:
        return problem
    if problem := _reported_harness_problem(text):
        return problem
    declared = set() if repair else _names(commands, "Acceptance missing")
    if (before or children) and _broken_run(text, declared if before else set()):
        return "acceptance setup, discovery or import failed. Fix the harness before testing the feature"
    for child in children:
        if problem := _child_problem(child):
            return problem
    if children and (not required or result.code != int(before)):
        return "nested acceptance requires approved criterion IDs and the outer exit must match the run phase"
    if before and (PASS_MARKER.search(text) or HTTP_ERROR.search(text) or COLLECTION_ERROR.search(text)
                   or _red_summary_conflict(text, repair or bool(required and existing))):
        return "acceptance output contains conflicting outcomes or a harness failure"
    tap, incomplete = execution.tap_outcomes(text)
    if incomplete or (tap is not None and before != bool(tap[1])):
        return "acceptance TAP result is incomplete or conflicts with the run phase"
    verification, problem = _verification(text, before=before, criteria=required if not repair and result.code == 1 else ())
    if problem:
        return problem
    if children and verification is None:
        return "nested acceptance requires an outer FLOW-VERIFICATION report"
    if verification and _summary_count_conflict(text, verification):
        return "FLOW-VERIFICATION counts conflict with the runner summary"
    if before and not repair and verification and verification["passed"] and not (required or existing):
        return "declare Acceptance criteria and Acceptance existing for a mixed red run"
    if not before and (not result.ok or _final_problem(text, required or existing or verification)):
        return "acceptance needs passing tests without failures or skips, or a consistent explicit verification report"
    lines = [line[len(PREFIX):] for line in text.splitlines() if line.startswith(PREFIX)]
    if not (required or existing or lines):
        return ""
    if (required or existing) and (not required or required & existing):
        return "specify new, distinct Acceptance criteria separately from Acceptance existing in the plan"
    try:
        line, = lines
        report = json.loads(line, object_pairs_hook=_unique)
        if not isinstance(report, dict) or report.pop("errors", []) != [] or set(report) != {"failed", "passed"}:
            raise ValueError
        for ids in report.values():
            if (not isinstance(ids, list) or not all(isinstance(i, str) for i in ids)
                    or len(set(ids)) != len(ids)):
                raise ValueError
    except (ValueError, RecursionError):
        return 'expected one FLOW-ACCEPTANCE JSON line with "failed" and "passed" arrays of criterion IDs'
    if set(report["failed"]) & set(report["passed"]):
        return "FLOW-ACCEPTANCE reports a criterion as both failed and passed"
    if verification and (verification["failed"] < len(report["failed"])
                         or verification["passed"] < len(report["passed"])):
        return "FLOW-VERIFICATION counts conflict with the reported acceptance criteria"
    if not (required or existing):
        if bool(report["failed"]) != before or (not before and not report["passed"]):
            return "FLOW-ACCEPTANCE criterion outcomes conflict with the run phase"
        return ""
    expected_fail = required if before else set()
    if repair and not children:
        expected_fail = set(report["failed"])
        if not expected_fail or not expected_fail <= (required | existing):
            return "expected a failure against an approved acceptance criterion"
    if set(report["failed"]) != expected_fail or set(report["passed"]) != (existing | required) - expected_fail:
        return "criterion mismatch: expected failed [%s], passed [%s]" % (
            ", ".join(sorted(expected_fail)), ", ".join(sorted((existing | required) - expected_fail)))
    if children and (verification["failed"], verification["passed"]) != (
            len(report["failed"]), len(report["passed"])):
        return "outer FLOW-VERIFICATION counts must match the reported acceptance IDs exactly"
    return ""


def initial_problem(result, commands, *, repair=False):
    """Return an actionable retry reason, or empty for a supported, relevant failing run."""
    if getattr(result, "timed_out", False):
        return "acceptance timed out before it could prove a failure"
    if getattr(result, "output_truncated", False):
        return "acceptance output was truncated"
    if problem := _reported_harness_problem(result.out):
        return problem
    if result.ok:
        return ("the acceptance tests pass before anything is built, so they cannot fail. "
                "prove the missing behavior before building")
    if result.code != 1:
        return "acceptance exited %s. Check the runner and test discovery" % result.code
    text = result.out.rstrip()
    missing = MISSING.findall(text)
    problem = report_problem(result, commands, before=True, repair=repair)
    if problem:
        return problem
    if (_names(commands, "Acceptance criteria") or _names(commands, "Acceptance existing")
            or any(line.startswith(VERIFICATION_PREFIX + " ") for line in text.splitlines())):
        return ""
    last = text.splitlines()[-1] if text else ""
    runs = RAN.findall(text)
    if runs:
        summary = re.fullmatch(r"FAILED \(failures=(\d+)\)", last)
        if len(runs) == 1 and int(runs[0]) > 0:
            count = int(runs[0])
            if (summary and 0 < int(summary[1]) <= count and (repair or int(summary[1]) == count)
                    and len(ASSERTION.findall(text)) == int(summary[1])):
                return ""
        return ("expected every new test to fail on its assertion. Check errors, skips and existing passes. "
                "Use Acceptance criteria and Acceptance existing for a mixed suite")
    pytest = PYTEST.fullmatch(last)
    if pytest and int(pytest[1]) > 0:
        assertions = re.findall(r"^E[ \t]+(?:assert |AssertionError\b)", text, re.M)
        if len(assertions) >= int(pytest[1]):
            return ""
    # A single Python assertion, or an explicitly declared missing product module.
    if text.count("Traceback (most recent call last):") == 1 and (
            ASSERTION.fullmatch(last) or (missing and MISSING.fullmatch(last))):
        return ""
    return ("inconclusive acceptance failure. Check test discovery and show a failing assertion "
            "or use the plan's named Acceptance criteria report")
