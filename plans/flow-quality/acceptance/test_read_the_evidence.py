"""Read the public guide and comparison locally, leaving reconciliation to the operator."""

from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[3]
README = (ROOT / "README.md").read_text(encoding="utf-8")
REPORT = ROOT / "docs/paired-benchmark.md"


class Reader(unittest.TestCase):
    # README.md presents Quick start and Modes before advanced templates, specialty selection, versions 2 and 3, routing and agent context. Advanced links remain discoverable.
    def test_quick_start_and_modes_precede_advanced_material_and_links(self):
        headings = [re.search(rf"(?im)^#+\s+{text}\s*$", README) for text in ("Quick start", "Modes")]
        self.assertTrue(all(headings))
        boundary = max(heading.end() for heading in headings)
        for topic in (r"\btemplates?\b", r"\bspecialt(?:y|ies)\b", r"\bv(?:ersion\s*)?2\b",
                      r"\bv(?:ersion\s*)?3\b", r"\brouting\b", r"\bcontext\b"):
            self.assertIsNone(re.search(topic, README[:boundary], re.I), f"{topic} precedes Quick start or Modes")
        for link in ("docs/block-flow-lifecycle.md", "docs/block-flow.md", "guides/flow-book.md"):
            self.assertIn(link, README[boundary:])

    def report(self):
        self.assertTrue(REPORT.is_file(), "missing docs/paired-benchmark.md")
        return REPORT.read_text(encoding="utf-8").lower()

    # A linked report gives reproduction steps, exact conditions, measurements grouped by engine and condition, and the limitations of two tasks. It discloses incomplete runs and unknown totals, separates observed behavior failures from launcher errors, and makes no claims of statistical significance.
    def test_linked_report_explains_reproduction_conditions_and_two_task_limit(self):
        self.assertIsNotNone(re.search(r"https://github\.com/[^\s)]+/docs/paired-benchmark\.md", README),
                             "README needs an absolute GitHub link to the report")
        report = self.report()
        for text in ("benchmarks/paired.py", "--dry-run", "--run", "--output", "0.65.0",
                     "claude", "sonnet", "codex", "direct", "flow", "small"):
            self.assertIn(text, report)
        self.assertRegex(report, r"\b(two|2)[ -](?:\w+[ -]){0,4}tasks?\b")
        self.assertRegex(report, r"limit|sample|generaliz|generalis|statistic|anecdot|illustrat|descriptive")

    # A linked report gives reproduction steps, exact conditions, measurements grouped by engine and condition, and the limitations of two tasks. It discloses incomplete runs and unknown totals, separates observed behavior failures from launcher errors, and makes no claims of statistical significance.
    # A real run measures wall seconds through the end of each direct session or small-mode drive including review. It reports all provider calls, usage coverage, failed hidden behaviors, interventions and completions, including permission errors and timeouts.
    def test_public_measurements_cover_calls_usage_failures_and_outcomes(self):
        report = self.report()
        for topic in (r"wall|elapsed|seconds", r"calls?|invocations?", r"usage|tokens?", r"hidden|defects?",
                      r"intervention|manual|human", r"complet|finish|success", r"review"):
            self.assertRegex(report, topic)
        # Engine/condition grouping may be expressed in rows, columns or section headings.
        for label in ("codex", "claude", "direct", "flow"):
            self.assertTrue(any(label in line and re.search(r"\d", line) for line in report.splitlines())
                            or re.search(rf"(?m)^#.*\b{label}\b|^\|.*\b{label}\b", report),
                            f"Missing results for {label}")
