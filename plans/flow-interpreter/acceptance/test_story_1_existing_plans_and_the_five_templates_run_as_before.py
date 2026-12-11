"""Story 1: existing plans and the five templates run as before.

A scripted session of each mode prints the same `next` lines with flow.json = mode_flow_v3(<mode>) as without it.
The golden recordings (`python3 tests/py/test_golden.py`) and the version 1 and 2 admission are checked by the
project's own tests and pass today, so they are not repeated here.
"""

import re
import unittest

from ffsupport import MODES, drive, mode_flow_v3, new_session

SHA = re.compile(r"\b[0-9a-f]{40}\b")


def plan_of(mode):
    one = (("01-a", "A", "—", ["Level: 2"]),)
    return one if mode == "fix" else one + (("02-b", "B", "01", ["Level: 2"]),)


class TemplateRunsLikeNoFlow(unittest.TestCase):
    def lines(self, mode, flow):
        s = new_session(self, mode, flow=flow, plan=plan_of(mode))
        out = s.start()
        self.assertTrue(out.startswith("OK "), out)
        played = drive(s, done_from=1)
        return [SHA.sub("<sha>", line) for line in played.lines]

    def parity(self, mode):
        without = self.lines(mode, None)
        self.assertTrue(without[-1].startswith("DONE"), without)
        template = mode_flow_v3(self, mode)
        self.assertEqual(template["version"], 3)
        self.assertEqual(template["flow"], mode)
        self.assertEqual(self.lines(mode, template), without)

    # - [ ] For a plan whose `flow.json` is `mode_flow_v3(<mode>)` unchanged, a scripted session prints the same
    #       `next` lines, in the same order, as the same session without `flow.json`, for each of the five modes.
    def test_the_fix_template_prints_the_same_next_lines(self):
        self.parity("fix")

    def test_the_small_template_prints_the_same_next_lines(self):
        self.parity("small")

    def test_the_feature_template_prints_the_same_next_lines(self):
        self.parity("feature")

    def test_the_careful_template_prints_the_same_next_lines(self):
        self.parity("careful")

    def test_the_explore_template_prints_the_same_next_lines(self):
        self.parity("explore")

    def test_the_five_modes_are_all_written_out(self):
        for mode in MODES:
            with self.subTest(mode=mode):
                flow = mode_flow_v3(self, mode)
                self.assertEqual((flow["flow"], flow["version"]), (mode, 3))
                self.assertTrue(flow["steps"])
        with self.assertRaises(ValueError):
            mode_flow_v3(self, "nonsense")


if __name__ == "__main__":
    unittest.main()
