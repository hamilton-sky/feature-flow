"""Evaluate optional execution evidence without requiring runner output from generic commands."""

import json
import re

VERIFICATION_PREFIX = "FLOW-VERIFICATION"
_REPORT = re.compile(r"^FLOW-VERIFICATION(?:\s|:|$)")
_EMPTY = re.compile(
    r"^(?:Ran 0 tests? in [^\n]+|(?:=+[ \t]*)?no tests ran in [\d.]+s(?:[ \t]*=+)?|"
    r"(?:=+[ \t]*)?(?:\d+ (?:skipped|deselected)(?:, )?)+ in [\d.]+s(?:[ \t]*=+)?)$",
)
_UNITTEST_RAN = re.compile(r"Ran (\d+) tests? in .+")
_UNITTEST_SKIPS = re.compile(r"OK \(skipped=(\d+)\)")


def _unique(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("duplicate result field")
    return fields


def report(text):
    """Return the optional structured result or a static reason its counts cannot be used."""
    return _parse([line for line in text.splitlines() if _REPORT.match(line)])


def _parse(lines):
    if not lines:
        return None, ""
    try:
        line, = lines
        if not line.startswith(VERIFICATION_PREFIX + " "):
            raise ValueError
        data = json.loads(line[len(VERIFICATION_PREFIX):], object_pairs_hook=_unique)
        counts = ("executed", "passed", "failed", "skipped", "errors")
        if not isinstance(data, dict) or set(data) != {"status", "failure_type", *counts}:
            raise ValueError
        if any(type(data[key]) is not int or data[key] < 0 for key in counts):
            raise ValueError
        if data["executed"] != data["passed"] + data["failed"] + data["errors"]:
            raise ValueError
    except (ValueError, RecursionError):
        return None, "expected one valid FLOW-VERIFICATION JSON line with consistent result counts"
    return data, ""


def problem(text, *, success=True):
    """Return a blocking reason for inconclusive execution, or empty when ordinary exit rules apply."""
    return problem_lines(text.splitlines(), success=success)


def problem_lines(lines, *, success=True):
    """Read one command's output incrementally so large successful logs stay on disk."""
    reports = []
    empty = False
    total = None
    for line in lines:
        line = line.rstrip("\r\n")
        if _REPORT.match(line) and len(reports) < 2:
            reports.append(line)
        if not line.strip():
            continue
        skipped = _UNITTEST_SKIPS.fullmatch(line)
        if _EMPTY.fullmatch(line) or (skipped and skipped[1] == total):
            empty = True
        ran = _UNITTEST_RAN.fullmatch(line)
        total = ran[1] if ran else None
    data, issue = _parse(reports)
    if issue:
        return issue
    if data is not None:
        if not data["executed"]:
            return "no checks executed (FLOW-VERIFICATION)"
        if data["errors"] or (success and (data["status"] != "passed" or data["failure_type"] is not None
                                           or data["failed"])):
            return "FLOW-VERIFICATION does not establish successful verification"
        if not success and (data["status"] != "failed" or data["failure_type"] != "product" or not data["failed"]):
            return "FLOW-VERIFICATION does not establish a product failure"
        return ""
    if empty:
        return "no checks executed (runner summary)"
    return ""
