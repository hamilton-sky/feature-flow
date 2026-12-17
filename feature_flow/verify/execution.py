"""Evaluate optional execution evidence without requiring runner output from generic commands."""

import json
import re

VERIFICATION_PREFIX = "FLOW-VERIFICATION"
CHILD_PREFIX = "FLOW-VERIFICATION-CHILD"
_CHILD_REPORT = re.compile(r"^FLOW-VERIFICATION-CHILD(?:\s|:|$)")
_REPORT = re.compile(r"^FLOW-VERIFICATION(?:\s|:|$)")
_EMPTY = re.compile(
    r"^(?:Ran 0 tests? in [^\n]+|(?:=+[ \t]*)?no tests ran in [\d.]+s(?:[ \t]*=+)?|"
    r"(?:=+[ \t]*)?(?:\d+ (?:skipped|deselected)(?:, )?)+ in [\d.]+s(?:[ \t]*=+)?)$",
)
# A process summary cannot override a diagnostic showing that the check could not run.
_INTERRUPTED = re.compile(
    r"^(?:HTTP/\d(?:\.\d)?\s+5\d\d\b|HTTP(?: status)?\s+5\d\d\b|"
    r"(?:GET|HEAD|POST|PUT|PATCH|DELETE|OPTIONS)\s+\S+\s+(?:HTTP/\d(?:\.\d)?['\"]?\s+)?5\d\d\b|"
    r"[1-9]\d*\s+(?:tests?|checks?)\s+(?:skipped|pending)\b|"
    r"(?:error:\s*)?(?:no tests (?:were )?found|cannot find module|the operation was aborted due to timeout)\b|"
    r"(?:error:\s*)?(?:timed out\b|timeout(?:error)?[: ]|(?:connect |listen |page\.goto: (?:net::)?)?"
    r"(?:EADDRINUSE|ECONNREFUSED|ERR_CONNECTION_REFUSED)\b))", re.I,
)
_UNITTEST_RAN = re.compile(r"Ran (\d+) tests? in .+")
_UNITTEST_SKIPS = re.compile(r"OK \(skipped=(\d+)\)")
_TAP_VERSION = re.compile(r"TAP version (?:13|14)")
_TAP_PLAN = re.compile(r"1\.\.(\d+)([ \t]+#[ \t]*SKIP(?:[ \t].*)?)?", re.I)
_TAP_POINT = re.compile(r"(?:not )?ok(?:[ \t].*)?")
_TAP_SKIP = re.compile(r"[ \t]#[ \t]*SKIP(?:[ \t]|$)", re.I)


def _unique(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("duplicate result field")
    return fields


def acceptance_output(text):
    """Parse line-framed child records without letting their payload create outer report lines."""
    outer, children = [], []
    for line in text.splitlines():
        if not _CHILD_REPORT.match(line.strip()):
            outer.append(line)
            continue
        try:
            if not line.startswith(CHILD_PREFIX + " "):
                raise ValueError
            child = json.loads(line[len(CHILD_PREFIX):], object_pairs_hook=_unique)
            if (not isinstance(child, dict) or set(child) != {"exit", "output"}
                    or type(child["exit"]) is not int or not 0 <= child["exit"] <= 255
                    or not isinstance(child["output"], str)):
                raise ValueError
        except (ValueError, RecursionError):
            return "", [], "expected a valid FLOW-VERIFICATION-CHILD JSON record"
        children.append(child)
    return "\n".join(outer) if children else text, children, ""


def tap_outcomes(text):
    """Return top-level TAP passed/failed counts, or flag an incomplete TAP transcript."""
    lines = text.splitlines()
    plans = [match for line in lines if (match := _TAP_PLAN.fullmatch(line))]
    if not plans and not any(_TAP_VERSION.fullmatch(line) for line in lines):
        return None, False
    points = [line for line in lines if _TAP_POINT.fullmatch(line)]
    incomplete = (len(plans) != 1 or plans[0][1] != str(len(points)) or not points
                  or any(re.search(r"[ \t]#[ \t]*(?:SKIP|TODO)\b", line, re.I) for line in points)
                  or any(line.startswith("Bail out!") for line in lines))
    failed = sum(line.startswith("not ok") for line in points)
    return (len(points) - failed, failed), incomplete


def report(text):
    """Return the optional structured result or a static reason its counts cannot be used."""
    return _read(text.splitlines())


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


def _read(lines):
    """Read one command's structured report and recognizable zero-execution results."""
    reports = []
    empty = interrupted = False
    total = None
    tap_version = tap_skip_plan = False
    tap_plan = None
    tap_points = tap_skips = 0
    for line in lines:
        line = line.rstrip("\r\n")
        if _CHILD_REPORT.match(line.strip()):
            return None, "FLOW-VERIFICATION-CHILD is supported only in acceptance evidence"
        if _REPORT.match(line) and len(reports) < 2:
            reports.append(line)
        if not line.strip():
            continue
        if not interrupted and _INTERRUPTED.match(line.lstrip()):
            interrupted = True
        skipped = _UNITTEST_SKIPS.fullmatch(line)
        if _EMPTY.fullmatch(line) or (skipped and skipped[1] == total):
            empty = True
        ran = _UNITTEST_RAN.fullmatch(line)
        total = ran[1] if ran else None
        if _TAP_VERSION.fullmatch(line):
            tap_version = True
        if plan := _TAP_PLAN.fullmatch(line):
            tap_plan = plan[1] if tap_plan is None else ""
            tap_skip_plan = bool(plan[2])
        if _TAP_POINT.fullmatch(line):
            tap_points += 1
            tap_skips += bool(_TAP_SKIP.search(line))
    # A single top-level TAP plan must account for every test point. Ignore nested plans and points.
    empty_tap = (tap_plan == str(tap_points) and tap_skips == tap_points
                 and (tap_points > 0 or tap_version or tap_skip_plan))
    data, issue = _parse(reports)
    if issue:
        return None, issue
    if interrupted:
        return None, "verification output shows an unavailable service, failed request, timeout or missing checks"
    if empty or empty_tap:
        if data and data["executed"]:
            return None, "FLOW-VERIFICATION counts conflict with the runner summary reporting no checks executed"
        return None, "no checks executed (runner summary)"
    return data, ""


def problem(text, *, success=True):
    """Return a blocking reason for inconclusive execution, or empty when ordinary exit rules apply."""
    return problem_lines(text.splitlines(), success=success)


def problem_lines(lines, *, success=True):
    """Read one command's output incrementally so large successful logs stay on disk."""
    return evidence_lines(lines, success=success)[1]


def evidence_lines(lines, *, success):
    """Return checked structured evidence, when supplied, and any execution issue."""
    data, issue = _read(lines)
    if issue:
        return None, issue
    if data is not None:
        if not data["executed"]:
            return None, "no checks executed (FLOW-VERIFICATION)"
        if data["errors"] or (success and (data["status"] != "passed" or data["failure_type"] is not None
                                           or data["failed"])):
            return None, "FLOW-VERIFICATION does not establish successful verification"
        if not success and (data["status"] != "failed" or data["failure_type"] != "product" or not data["failed"]):
            return None, "FLOW-VERIFICATION does not establish a product failure"
    return data, ""
