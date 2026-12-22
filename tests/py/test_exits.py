"""The driver's exit codes: one module defines them, and the table in docs/ci.md lists exactly those."""

import re
import sys
import unittest

import helpers

sys.path.insert(0, str(helpers.ROOT))
from skywrights.commands import drive_result
from skywrights.infra import exits


def documented():
    """The codes in the first column of the Exit codes table of docs/ci.md; "14, 15" is two codes."""
    text = (helpers.ROOT / "docs" / "ci.md").read_text(encoding="utf-8")
    table = text.split("\n## Exit codes\n", 1)[1].split("\n## ", 1)[0]
    codes = set()
    for row in re.findall(r"^\|\s*(\d+(?:,\s*\d+)*)\s*\|", table, re.M):
        codes.update(int(n) for n in row.split(","))
    return codes


class Exits(unittest.TestCase):
    def test_the_ci_table_lists_exactly_the_codes_of_exits_py(self):
        self.assertEqual(documented(), set(exits.CODES) | {exits.DONE})

    def test_every_reason_has_one_code_and_the_driver_result_uses_them(self):
        self.assertEqual(len(set(exits.BY_REASON.values())), len(exits.BY_REASON))
        self.assertIs(drive_result.EXIT_CODES, exits.BY_REASON)
        self.assertEqual(drive_result.OTHER, exits.OTHER)
        self.assertEqual(drive_result.exit_code("anything else"), exits.OTHER)

    def test_the_codes_are_the_contract_ones(self):
        self.assertEqual(sorted(exits.BY_REASON.values()) + [exits.OTHER], [0, 10, 11, 12, 13, 14, 15, 16, 18, 17])


if __name__ == "__main__":
    unittest.main()
