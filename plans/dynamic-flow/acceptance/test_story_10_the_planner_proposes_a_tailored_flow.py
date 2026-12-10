"""Story 10: the planner proposes a tailored flow; the plan reviewer and the plan check hold it to the floor."""

import json
import os
import subprocess
import sys
import unittest

import dynflow_support as s
from helpers import Repo, ticket_text


def broken_flow():
    flow = s.mode_flow("careful")
    flow["steps"] = [step for step in flow["steps"] if step["id"] != "floor-guard"]
    s.step_of(flow, "tickets")["inputs"]["steps"].remove("floor-guard")
    s.step_of(flow, "footprint")["needs"] = ["ticket-gate"]
    return flow


def write_plan(folder, flow=None):
    (folder / "tasks").mkdir(parents=True, exist_ok=True)
    for slug, title, blocked in (("01-a", "A", "—"), ("02-b", "B", "01")):
        (folder / "tasks" / ("%s.md" % slug)).write_text(
            ticket_text(title, "open", blocked).replace("Test first: no\n", "Test first: no\nCheck: none a fixture\n"),
            encoding="utf-8")
    for name, text in (("spec.md", "# Spec\n"), ("map.md", "# Map: g\n"), ("learnings.md", "# Learnings: g\n"),
                       ("commands.md", "# Commands: g\n\nTest: `true`\n")):
        (folder / name).write_text(text, encoding="utf-8")
    if flow is not None:
        (folder / "flow.json").write_text(json.dumps(flow, indent=2) + "\n", encoding="utf-8")


class PlannerGuides(unittest.TestCase):
    # `guides/plan.md` tells the planner when and how to write `flow.json` in the draft (from `blocks mode <mode>`,
    # the book, `blocks validate` and `blocks diff`); `guides/plan-review.md` tells the plan reviewer to check it.
    def test_the_plan_guide_tells_the_planner_how_to_write_flow_json(self):
        text = (s.ROOT / "guides" / "plan.md").read_text(encoding="utf-8")
        for needle in ("flow.json", "blocks mode", "blocks validate", "blocks diff"):
            self.assertIn(needle, text)
        self.assertTrue("blocks book" in text or "flow-book" in text, "the guide does not point at the book")

    def test_the_plan_review_guide_tells_the_reviewer_to_check_it(self):
        text = (s.ROOT / "guides" / "plan-review.md").read_text(encoding="utf-8")
        self.assertIn("flow.json", text)
        self.assertIn("floor", text.lower())


@s.requires_blocks
class PlanCheck(unittest.TestCase):
    def setUp(self):
        self.repo = Repo(tickets=())
        self.addCleanup(self.repo.close)
        self.plan = self.repo.path("plans/g")

    def lint(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith("FLOW_")}
        run = subprocess.run([sys.executable, str(s.ROOT / "scripts" / "flow-status.py"), "g", "--lint"],
                             cwd=str(self.repo.dir), env=env, capture_output=True, text=True, timeout=120)
        return run.returncode, run.stdout

    # `flow-status.py <feature> --lint` on a plan whose `flow.json` fails validation exits 1 with an error line
    # naming `flow.json` and the first issue; a valid one passes; a plan without `flow.json` gets no new line.
    def test_lint_holds_flow_json_to_validation(self):
        write_plan(self.plan)
        code, out = self.lint()
        self.assertEqual(code, 0, out)
        self.assertNotIn("flow.json", out)
        (self.plan / "flow.json").write_text(json.dumps(s.example_flow(), indent=2), encoding="utf-8")
        code, out = self.lint()
        self.assertEqual(code, 0, out)
        self.assertNotIn("flow.json", out)
        (self.plan / "flow.json").write_text(json.dumps(broken_flow(), indent=2), encoding="utf-8")
        code, out = self.lint()
        self.assertEqual(code, 1, out)
        named = [line for line in out.splitlines() if "flow.json" in line]
        self.assertTrue(named, out)
        self.assertIn("floor-guard", named[0])

    # `plan-accept` refuses a draft whose `flow.json` fails validation (it runs the same lint).
    def test_plan_accept_refuses_a_draft_with_an_invalid_flow(self):
        draft = self.repo.path(".feature-flow/state/draft/g")
        write_plan(draft, broken_flow())
        env = {k: v for k, v in os.environ.items() if not k.startswith("FLOW_")}

        def accept():
            run = subprocess.run([sys.executable, "scripts/flow.py", "g", "plan-accept"], cwd=str(self.repo.dir),
                                 env=env, capture_output=True, text=True, timeout=120)
            return run.returncode, run.stdout.strip()

        code, out = accept()
        self.assertEqual(code, 1, out)
        self.assertTrue(out.startswith("STOP the draft fails the plan check"), out)
        self.assertIn("flow.json", out)
        self.assertFalse(self.plan.exists())
        (draft / "flow.json").write_text(json.dumps(s.example_flow(), indent=2) + "\n", encoding="utf-8")
        code, out = accept()
        self.assertEqual((code, out), (0, "OK plans/g"))
        self.assertTrue((self.plan / "flow.json").is_file())


if __name__ == "__main__":
    unittest.main()
