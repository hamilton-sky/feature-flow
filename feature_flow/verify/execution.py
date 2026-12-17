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
_TAP_DIRECTIVE = re.compile(r"[ \t]#[ \t]*(SKIP|TODO)(?:[ \t]|$)", re.I)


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


class _Tap:
    def __init__(self):
        self.version = self.skip_plan = self.bailout = self.duplicate_plan = False
        self.plan = None
        self.passed = self.failed = self.skipped = self.todo = 0

    def read(self, line):
        if _TAP_VERSION.fullmatch(line):
            self.version = True
        elif plan := _TAP_PLAN.fullmatch(line):
            self.duplicate_plan |= self.plan is not None
            self.plan, self.skip_plan = plan[1], bool(plan[2])
        elif _TAP_POINT.fullmatch(line):
            directive = _TAP_DIRECTIVE.search(line)
            if directive and directive[1].upper() == "SKIP":
                self.skipped += 1
            elif directive:
                self.todo += 1
            elif line.startswith("not ok"):
                self.failed += 1
            else:
                self.passed += 1
        elif line.startswith("Bail out!"):
            self.bailout = True

    @property
    def points(self):
        return self.passed + self.failed + self.skipped + self.todo

    @property
    def recognized(self):
        return self.version or self.skip_plan or self.bailout or (self.plan is not None and self.points)

    @property
    def malformed(self):
        return (self.duplicate_plan or self.plan != str(self.points) or self.bailout
                or (self.skip_plan and self.points > 0))


def tap_outcomes(text):
    """Return top-level TAP passed/failed counts and whether any checks were incomplete."""
    tap = _Tap()
    for line in text.splitlines():
        tap.read(line)
    if not tap.recognized:
        return None, False
    return (tap.passed, tap.failed), tap.malformed or bool(tap.skipped or tap.todo or not tap.points)


def report(text):
    """Return the optional structured result or a static reason its counts cannot be used."""
    data, _, issue = _read(text.splitlines())
    return data, issue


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
    tap = _Tap()
    for line in lines:
        line = line.rstrip("\r\n")
        if _CHILD_REPORT.match(line.strip()):
            return None, tap, "FLOW-VERIFICATION-CHILD is supported only in acceptance evidence"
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
        tap.read(line)
    data, issue = _parse(reports)
    if issue:
        return None, tap, issue
    if interrupted:
        return None, tap, "verification output shows an unavailable service, failed request, timeout or missing checks"
    if tap.recognized and tap.malformed:
        return None, tap, "incomplete TAP result"
    empty_tap = tap.recognized and not (tap.passed or tap.failed)
    if empty or empty_tap:
        if data and data["executed"]:
            return None, tap, "FLOW-VERIFICATION counts conflict with the runner summary reporting no checks executed"
        return None, tap, "no checks executed (runner summary)"
    if data and tap.recognized and (data["passed"], data["failed"], data["skipped"]) != (
            tap.passed, tap.failed, tap.skipped + tap.todo):
        return None, tap, "FLOW-VERIFICATION counts conflict with the TAP runner summary"
    return data, tap, ""


def problem(text, *, success=True):
    """Return a blocking reason for inconclusive execution, or empty when ordinary exit rules apply."""
    return problem_lines(text.splitlines(), success=success)


def problem_lines(lines, *, success=True):
    """Read one command's output incrementally so large successful logs stay on disk."""
    return evidence_lines(lines, success=success)[1]


def evidence_lines(lines, *, success):
    """Return checked structured evidence, when supplied, and any execution issue."""
    data, tap, issue = _read(lines)
    if issue:
        return None, issue
    if tap.recognized and success == bool(tap.failed):
        return None, "TAP runner summary conflicts with the command exit status"
    if data is not None:
        if not data["executed"]:
            return None, "no checks executed (FLOW-VERIFICATION)"
        if data["errors"] or (success and (data["status"] != "passed" or data["failure_type"] is not None
                                           or data["failed"])):
            return None, "FLOW-VERIFICATION does not establish successful verification"
        if not success and (data["status"] != "failed" or data["failure_type"] != "product" or not data["failed"]):
            return None, "FLOW-VERIFICATION does not establish a product failure"
    return data, ""
