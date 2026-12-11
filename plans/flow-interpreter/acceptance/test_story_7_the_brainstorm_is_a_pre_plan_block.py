"""Story 7: the brainstorm is a pre-plan block."""

import re
import unittest

from ffsupport import drop_step, mode_flow_v3, new_session

STEP_LINE = re.compile(r"STEP (\S+) (\S+)\Z")


def position(flow, ident):
    return next((i for i, s in enumerate(flow["steps"]) if s["id"] == ident), -1)


class BrainstormInTheTemplate(unittest.TestCase):
    # - [ ] `mode_flow_v3("careful")` and `mode_flow_v3("explore")` contain a `brainstorm` step before `plan` ...
    def test_careful_and_explore_have_a_brainstorm_step_before_plan(self):
        for mode in ("careful", "explore"):
            with self.subTest(mode=mode):
                flow = mode_flow_v3(self, mode)
                brainstorms = [i for i, s in enumerate(flow["steps"]) if s["type"] == "brainstorm"]
                self.assertEqual(len(brainstorms), 1)
                # careful's plan step is `plan`; explore's plan steps keep their version 1 ids
                plans = ["plan"] if mode == "careful" else ["feature-planning", "careful-planning"]
                for ident in plans:
                    plan = position(flow, ident)
                    self.assertGreaterEqual(plan, 0, ident)
                    self.assertLess(brainstorms[0], plan, ident)

    # - [ ] ... `mode_flow_v3("feature")` contains it with `offer: true` (offered for a fuzzy idea) ...
    def test_feature_has_a_brainstorm_step_that_is_offered(self):
        flow = mode_flow_v3(self, "feature")
        brainstorms = [s for s in flow["steps"] if s["type"] == "brainstorm"]
        self.assertEqual(len(brainstorms), 1)
        self.assertIs(brainstorms[0]["inputs"]["offer"], True)
        self.assertLess(flow["steps"].index(brainstorms[0]), position(flow, "plan"))

    # - [ ] ... `small` and `fix` contain none.
    def test_small_and_fix_have_no_brainstorm_step(self):
        for mode in ("small", "fix"):
            with self.subTest(mode=mode):
                flow = mode_flow_v3(self, mode)
                self.assertEqual([s["id"] for s in flow["steps"] if s["type"] == "brainstorm"], [])


class PlanSteps(unittest.TestCase):
    def plan_steps(self, mode, flow=None):
        s = new_session(self, mode, flow=flow, acceptance=False)
        rc, out = s.call("plan-steps")
        self.assertEqual(rc, 0, out)
        return out.splitlines()

    # - [ ] `python3 scripts/flow.py <feature> plan-steps` (through the trusted runner) prints the mode's pre-plan
    #       steps in order, one `STEP <id> <type>` line each, taken from the template.
    def test_plan_steps_prints_the_pre_plan_steps_of_each_mode_in_template_order(self):
        for mode in ("fix", "small", "feature", "careful", "explore"):
            with self.subTest(mode=mode):
                lines = self.plan_steps(mode)
                self.assertTrue(lines)
                template = mode_flow_v3(self, mode)
                types = {s["id"]: s["type"] for s in template["steps"]}
                order = [s["id"] for s in template["steps"]]
                shown = []
                for line in lines:
                    found = STEP_LINE.match(line)
                    self.assertTrue(found, "not a STEP <id> <type> line: %r" % line)
                    self.assertEqual(types.get(found.group(1)), found.group(2), line)
                    shown.append(found.group(1))
                self.assertEqual(shown, sorted(shown, key=order.index), "not in the template's order")
                self.assertNotIn("tickets", shown)  # the build is not pre-plan
                self.assertNotIn("build", shown)

    def test_plan_steps_starts_a_careful_plan_with_the_brainstorm_and_has_none_for_small(self):
        self.assertEqual(self.plan_steps("careful")[0], "STEP brainstorm brainstorm")
        self.assertIn("plan", [line.split()[1] for line in self.plan_steps("small")])
        self.assertNotIn("brainstorm", [line.split()[1] for line in self.plan_steps("small")])
        self.assertNotIn("brainstorm", [line.split()[1] for line in self.plan_steps("fix")])

    # - [ ] A feature's own `flow.json` never changes the pre-plan steps (it does not exist yet): `plan-steps` reads
    #       the mode's template.
    def test_a_features_own_flow_json_does_not_change_the_pre_plan_steps(self):
        plain = self.plan_steps("careful")
        self.assertEqual(plain[0], "STEP brainstorm brainstorm")
        edited = drop_step(mode_flow_v3(self, "careful"), "brainstorm")
        self.assertEqual(self.plan_steps("careful", flow=edited), plain)


if __name__ == "__main__":
    unittest.main()
