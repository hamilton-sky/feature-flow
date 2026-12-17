"""Evaluate optional execution evidence without requiring runner output from generic commands."""

import json
import re

VERIFICATION_PREFIX = "FLOW-VERIFICATION"
_REPORT = re.compile(r"^FLOW-VERIFICATION(?:[ \t:]|$)")
_EMPTY = re.compile(
    r"^(?:Ran 0 tests? in [^\n]+|(?:=+[ \t]*)?no tests ran in [\d.]+s(?:[ \t]*=+)?|"
    r"(?:=+[ \t]*)?(?:\d+ (?:skipped|deselected)(?:, )?)+ in [\d.]+s(?:[ \t]*=+)?)$",
    re.M,
)
_UNITTEST_SKIPS = re.compile(r"^Ran (\d+) tests? in [^\n]+\n\s*OK \(skipped=(\d+)\)$", re.M)


def _unique(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("duplicate result field")
    return fields


def report(text):
    """Return the optional structured result or a static reason its counts cannot be used."""
    lines = [line for line in text.splitlines() if _REPORT.match(line)]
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
    text = text.replace("\r\n", "\n")
    data, issue = report(text)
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
    if _EMPTY.search(text) or any(total == skipped for total, skipped in _UNITTEST_SKIPS.findall(text)):
        return "no checks executed (runner summary)"
    return ""
