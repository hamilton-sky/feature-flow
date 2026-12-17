"""Interpret a pre-build red run. An arbitrary failed command proves nothing about the product."""

import json
import re

from feature_flow.plan import tickets

PREFIX = "FLOW-ACCEPTANCE "
ASSERTION = re.compile(r"^AssertionError(?::.*)?$", re.M)
MISSING = re.compile(r"^ModuleNotFoundError: No module named '([^']+)'$", re.M)
RAN = re.compile(r"^Ran (\d+) tests? in .+$", re.M)
PYTEST = re.compile(r"^=*\s*(\d+) failed in [0-9.]+s(?: \([^)]+\))?\s*=*$")


def _names(commands, key):
    return set(tickets.commands_text_value(commands, key).replace(",", " ").split())


def _unique(pairs):
    if len(pairs) != len(dict(pairs)):
        raise ValueError("duplicate result field")
    return dict(pairs)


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


def _final_problem(text, named):
    """Only runner summaries and explicit evidence establish final success."""
    if re.search(r"^(?:FAILED\b|OK \(.*(?:expected failures|skipped)=|Ran 0 tests? in |"
                 r"(?:=+ )?no tests ran\b|\s*0 passing\b|\w*(?:Error|Exception):)", text, re.M):
        return True
    summaries = re.findall(r"^=*[ \t]*((?:\d+ [a-zA-Z]+(?:, )?)+) in [\d.]+s", text, re.M)
    if any(re.search(r"\b(?:failed|errors?|skipped|xfailed|xpassed)\b|\b0 passed\b", row) for row in summaries):
        return True
    if named:
        return False  # exact criteria are checked separately below
    return not (re.search(r"^Ran [1-9]\d* tests? in [^\n]+\s+OK\s*$", text, re.M)
                or any(re.search(r"\b[1-9]\d* passed\b", row) for row in summaries)
                or re.search(r"^(?:FLOW-ACCEPTANCE: PASS|[ \t]*[1-9]\d* passing\b.*)$", text, re.M))


def observed(commands):
    """Only called after an exact pre-build match."""
    new = _names(commands, "Acceptance criteria")
    existing = _names(commands, "Acceptance existing")
    return "failed [%s], passed [%s]" % (", ".join(sorted(new)), ", ".join(sorted(existing))) if new else ""


def report_problem(result, commands, *, before):
    """Optional explicit outcomes for mixed suites and runners with no standard assertion output."""
    required = _names(commands, "Acceptance criteria")
    existing = _names(commands, "Acceptance existing")
    if getattr(result, "timed_out", False) or getattr(result, "output_truncated", False):
        return "acceptance report incomplete after timeout or truncated output"
    if not before and _final_problem(result.out, required or existing):
        return "acceptance needs passing tests without failures or skips, or an explicit FLOW-ACCEPTANCE: PASS"
    if not (required or existing):
        return ""
    if not required or required & existing:
        return "specify new, distinct Acceptance criteria separately from Acceptance existing in the plan"
    lines = [line[len(PREFIX):] for line in result.out.splitlines() if line.startswith(PREFIX)]
    try:
        line, = lines
        report = json.loads(line, object_pairs_hook=_unique)
        if not isinstance(report, dict) or set(report) != {"failed", "passed"}:
            raise ValueError
        for ids in report.values():
            if (not isinstance(ids, list) or not all(isinstance(i, str) for i in ids)
                    or len(set(ids)) != len(ids)):
                raise ValueError
    except (ValueError, RecursionError):
        return 'expected one FLOW-ACCEPTANCE JSON line with "failed" and "passed" arrays of criterion IDs'
    expected_fail = required if before else set()
    if set(report["failed"]) != expected_fail or set(report["passed"]) != (existing | required) - expected_fail:
        return "criterion mismatch: expected failed [%s], passed [%s]" % (
            ", ".join(sorted(expected_fail)), ", ".join(sorted((existing | required) - expected_fail)))
    return ""


def initial_problem(result, commands):
    """Return an actionable retry reason, or empty for a supported, relevant failing run."""
    if getattr(result, "timed_out", False):
        return "acceptance timed out before it could prove a failure"
    if getattr(result, "output_truncated", False):
        return "acceptance output was truncated"
    if result.ok:
        return ("the acceptance tests pass before anything is built, so they cannot fail. "
                "prove the missing behavior before building")
    if result.code != 1:
        return "acceptance exited %s. Check the runner and test discovery" % result.code
    text = result.out.rstrip()
    missing = MISSING.findall(text)
    declared = _names(commands, "Acceptance missing")
    if _broken_run(text, declared):
        return "acceptance setup, discovery or import failed. Fix the harness before testing the feature"
    if _names(commands, "Acceptance criteria") or _names(commands, "Acceptance existing"):
        return report_problem(result, commands, before=True)
    last = text.splitlines()[-1] if text else ""
    runs = RAN.findall(text)
    if runs:
        summary = re.fullmatch(r"FAILED \(failures=(\d+)\)", last)
        if len(runs) == 1 and int(runs[0]) > 0:
            count = int(runs[0])
            if summary and int(summary[1]) == count and len(ASSERTION.findall(text)) == count:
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
