"""Route by facts: the conductor evaluates the `when` steps hung at the five boundaries and records each route."""

import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

from helpers import ROOT, Repo

sys.path.insert(0, str(ROOT))

from feature_flow.infra.block_evidence import read_progress
from feature_flow.plan.block_modes import mode_flow

FLOW = "plans/f/flow.json"
COMMANDS = "plans/f/commands.md"
TICKET = "plans/f/tasks/01-a.md"
MARKS = ".feature-flow/state/ran"
VERIFY = (
    "import sys\n"
    "from pathlib import Path\n"
    "state = Path('.feature-flow/state')\n"
    "if state.is_dir():\n"
    "    with (state / 'ran').open('a') as history:\n"
    "        print(sys.argv[1], file=history)\n"
    "print('stdout from ' + sys.argv[1])\n"
    "sys.exit(int(Path('failure').exists()))\n"
)
GATE = "import sys\nfrom pathlib import Path\nsys.exit(int(Path('gatefail').exists()))\n"


def when(name, at, condition, then, otherwise=None, reason="Route it on the facts."):
    inputs = {"condition": condition, "then": list(then)}
    if otherwise is not None:
        inputs["otherwise"] = list(otherwise)
    return {"id": name, "type": "when", "version": 2, "at": at, "inputs": inputs, "reason": reason}


def check(name, command="compat"):
    return {"id": name, "type": "run_check", "version": 1, "inputs": {"check_id": command},
            "reason": "Run the named check."}


def review(name):
    return {"id": name, "type": "review", "version": 2, "reason": "One more look.",
            "inputs": {"reviewers": 1, "rounds": 2, "on_fail": "build", "scope": "ticket"}}


@unittest.skipUnless(importlib.util.find_spec("jsonschema"), "requires the optional blocks extra")
class RouteByFacts(unittest.TestCase):
    def setUp(self):
        self.repo = Repo(tickets=(("01-a", "Check compatibility", "—"),))
        self.addCleanup(self.repo.close)
        self.token = None
        py = sys.executable
        self.repo.path(COMMANDS).write_text(
            "# Commands\n\nMode: fix\nBuild: `\"%s\" -c pass`\nTest: `\"%s\" gate_test.py`\n"
            "Block check compat: `\"%s\" verify_feature.py compat`\n"
            "Block check boundary: `\"%s\" verify_feature.py boundary`\n" % (py, py, py, py), encoding="utf-8")
        self.repo.path("verify_feature.py").write_text(VERIFY, encoding="utf-8")
        self.repo.path("gate_test.py").write_text(GATE, encoding="utf-8")
        self.repo.commit("approve the commands")

    # ---- the harness ----------------------------------------------------

    def write_flow(self, *steps):
        flow = mode_flow("fix")
        flow["version"] = 2
        indexed = {step["id"]: step for step in flow["steps"]}
        for step in steps:
            if step.get("at") == "after_tickets":
                indexed["build-approved"]["inputs"]["then"].append(step["id"])
            elif "at" in step:
                indexed["tickets"]["inputs"]["steps"].append(step["id"])
            flow["steps"].append(step)
        self.repo.path(FLOW).write_text(json.dumps(flow, indent=2) + "\n", encoding="utf-8")
        self.repo.commit("plan(f): approve flow")
        code, out = self.repo.flow("start")
        self.assertEqual(code, 0, out)
        self.token = out.split()[1]

    def flow(self, *args, want=0):
        code, out = self.repo.flow(*args, FLOW_SESSION=self.token)
        self.assertEqual(code, want, out)
        return out

    def build(self, files=None):
        for name, text in (files or {}).items():
            path = self.repo.path(name)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        self.repo.resolve(TICKET)

    def pass_reviews(self, out):
        with tempfile.TemporaryDirectory() as tmp:
            reply = Path(tmp) / "reply.md"
            reply.write_text("REVIEW: PASS\n", encoding="utf-8")
            while out.startswith("REVIEW"):
                self.flow("verdict", str(reply))
                out = self.flow("next")
        return out

    def progress(self):
        return read_progress(self.repo.state())

    def marks(self):
        path = self.repo.path(MARKS)
        return path.read_text(encoding="utf-8").splitlines() if path.exists() else []

    # ---- a route at after_build -------------------------------------------

    def test_touches_routes_to_a_registered_check_and_records_then(self):
        self.write_flow(when("auth-touch", "after_build", {"touches": "src/auth/"}, ["auth-check"]),
                        check("auth-check"))
        self.assertTrue(self.flow("next").startswith("BUILD "))
        self.build({"src/auth/login.py": "x = 1\n"})
        out = self.flow("next")
        self.assertTrue(out.startswith("REVIEW "), out)
        self.assertEqual(self.marks(), ["compat"])
        route, = self.progress()["routes"]
        self.assertEqual((route["step"], route["boundary"], route["ticket"], route["kind"], route["selected"],
                          route["by"]), ("auth-touch", "after_build", "01", "when", "then", "script"))
        self.assertIn("touches", route["reason"])
        self.assertIn("BLOCK-ROUTE auth-touch then script", self.repo.log())
        row, = self.progress()["checks"]
        self.assertEqual((row["status"], row["ticket"], row["check_id"]), ("passed", "01", "compat"))
        self.assertEqual(self.pass_reviews(out).split()[0], "DONE")
        self.assertEqual(self.marks(), ["compat"])
        self.assertEqual(len(self.progress()["routes"]), 1)

    def test_required_routed_check_is_rechecked_at_a_later_revision(self):
        self.write_flow(when("auth-touch", "after_build", {"touches": "src/auth/"}, ["auth-check"]),
                        check("auth-check"))
        self.flow("next")
        self.build({"src/auth/login.py": "x = 1\n"})
        self.assertIn("DONE f", self.pass_reviews(self.flow("next")))
        self.repo.path("failure").touch()
        self.repo.commit("introduce regression")
        self.assertIn("Block Flow check auth-check@01 failed", self.flow("next", want=1))
        self.assertEqual(self.marks(), ["compat", "compat"])

    def test_a_ticket_that_does_not_touch_the_path_records_otherwise(self):
        self.write_flow(when("auth-touch", "after_build", {"touches": "src/auth/"}, ["auth-check"], ["other-check"]),
                        check("auth-check"), check("other-check", "boundary"))
        self.flow("next")
        self.build({"docs/a.md": "text\n"})
        self.assertTrue(self.flow("next").startswith("REVIEW "))
        self.assertEqual(self.marks(), ["boundary"])
        self.assertEqual([row["selected"] for row in self.progress()["routes"]], ["otherwise"])
        self.assertIn("BLOCK-ROUTE auth-touch otherwise script", self.repo.log())

    def test_a_when_without_otherwise_records_none(self):
        self.write_flow(when("auth-touch", "after_build", {"touches": "src/auth/"}, ["auth-check"]),
                        check("auth-check"))
        self.flow("next")
        self.build({"docs/a.md": "text\n"})
        self.assertTrue(self.flow("next").startswith("REVIEW "))
        self.assertEqual(self.marks(), [])
        self.assertEqual([row["selected"] for row in self.progress()["routes"]], ["none"])
        self.assertIn("BLOCK-ROUTE auth-touch none script", self.repo.log())
        self.assertEqual(self.progress()["checks"], [])

    def test_a_failing_routed_check_sends_the_ticket_back_with_its_output(self):
        self.write_flow(when("auth-touch", "after_build", {"touches": "src/auth/"}, ["auth-check"]),
                        check("auth-check"))
        self.flow("next")
        self.build({"src/auth/login.py": "x = 1\n", "failure": "regression\n"})
        out = self.flow("next")
        self.assertTrue(out.startswith("BUILD "), out)
        text = self.repo.path(TICKET).read_text(encoding="utf-8")
        self.assertIn("Status: open", text)
        self.assertIn("stdout from compat", text)
        row, = self.progress()["checks"]
        self.assertEqual(row["status"], "failed")
        self.assertEqual(self.marks(), ["compat"])

    def test_a_route_to_build_sends_the_ticket_back_with_the_reason(self):
        self.write_flow(when("auth-touch", "after_build", {"touches": "src/auth/"}, ["build"],
                             reason="Sign-in code is rebuilt with the security notes."))
        self.flow("next")
        self.build({"src/auth/login.py": "x = 1\n"})
        out = self.flow("next")
        self.assertTrue(out.startswith("BUILD "), out)
        text = self.repo.path(TICKET).read_text(encoding="utf-8")
        self.assertIn("Sign-in code is rebuilt with the security notes.", text)
        self.assertIn("Status: open", text)
        self.assertEqual([row["selected"] for row in self.progress()["routes"]], ["then"])

    def test_a_target_that_needs_a_later_phase_stops(self):
        self.write_flow(when("auth-touch", "after_build", {"mode": "fix"}, ["extra-review"]),
                        review("extra-review"))
        self.flow("next")
        self.build()
        out = self.flow("next", want=1)
        self.assertIn("STOP Block Flow step extra-review is an extra review of the ticket, which runs at after_review", out)

    # ---- before_build, on_fail, after_review ------------------------------

    def test_a_route_to_stop_at_before_build_repeats_the_same_stop(self):
        self.write_flow(when("hold", "before_build", {"mode": "fix"}, ["stop"], reason="Hold for the user."))
        first = self.flow("next", want=1)
        self.assertIn("STOP 01-a stopped by Block Flow step hold: Hold for the user.", first)
        self.assertEqual(self.flow("next", want=1), first)
        self.assertEqual(self.flow("next", want=1), first)
        routes = self.progress()["routes"]
        self.assertEqual([(row["step"], row["boundary"], row["selected"]) for row in routes],
                         [("hold", "before_build", "then")])

    def test_a_route_to_build_at_before_build_carries_on(self):
        self.write_flow(when("go", "before_build", {"mode": "fix"}, ["build"]))
        self.assertTrue(self.flow("next").startswith("BUILD "))
        self.assertEqual([row["selected"] for row in self.progress()["routes"]], ["then"])

    def test_two_failures_stop_at_on_fail_and_every_next_prints_the_same_stop(self):
        self.write_flow(when("twice-failed", "on_fail", {"failures": {"at_least": 2}}, ["stop"],
                             reason="Two failed rounds usually mean the plan."))
        self.flow("next")
        self.build({"gatefail": "broken\n"})
        self.assertTrue(self.flow("next").startswith("BUILD "))
        self.assertEqual([row["selected"] for row in self.progress()["routes"]], ["none"])
        self.build()
        first = self.flow("next", want=1)
        self.assertIn("STOP 01-a stopped by Block Flow step twice-failed: Two failed rounds usually mean the plan.",
                      first)
        self.assertEqual(self.flow("next", want=1), first)
        self.assertEqual(self.flow("next", want=1), first)
        routes = self.progress()["routes"]
        self.assertEqual([(row["boundary"], row["selected"]) for row in routes], [("on_fail", "none"),
                                                                                   ("on_fail", "then")])
        self.assertIn("failures=2", routes[1]["reason"])
        self.assertEqual(self.repo.log().count("BLOCK-ROUTE twice-failed then script"), 1)

    def test_after_review_runs_before_the_ticket_is_resolved(self):
        self.write_flow(when("late", "after_review", {"touches": "src/auth/"}, ["auth-check"]), check("auth-check"))
        self.flow("next")
        self.build({"src/auth/login.py": "x = 1\n"})
        out = self.flow("next")
        self.assertTrue(out.startswith("REVIEW "), out)
        self.assertEqual(self.marks(), [])
        self.assertEqual(self.progress()["routes"], [])
        self.assertEqual(self.pass_reviews(out).split()[0], "DONE")
        self.assertEqual(self.marks(), ["compat"])
        route, = self.progress()["routes"]
        self.assertEqual((route["boundary"], route["selected"]), ("after_review", "then"))

    # ---- after_tickets ----------------------------------------------------

    def test_after_tickets_routes_on_the_size_of_the_diff_to_a_feature_check(self):
        self.write_flow(when("big", "after_tickets", {"diff_lines": {"at_least": 3}}, ["feature-check"]),
                        check("feature-check"))
        self.flow("next")
        self.build({"big.py": "a = 1\nb = 2\nc = 3\nd = 4\n"})
        out = self.pass_reviews(self.flow("next"))
        self.assertTrue(out.startswith("DONE"), out)
        self.assertEqual(self.marks(), ["compat"])
        route, = self.progress()["routes"]
        self.assertEqual((route["step"], route["boundary"], route["ticket"], route["selected"]),
                         ("big", "after_tickets", None, "then"))
        self.assertIn("diff_lines", route["reason"])
        row, = self.progress()["checks"]
        self.assertEqual((row["boundary"], row["status"]), ("feature", "passed"))

    def test_after_tickets_with_a_small_diff_records_none(self):
        self.write_flow(when("big", "after_tickets", {"diff_lines": {"at_least": 500}}, ["feature-check"]),
                        check("feature-check"))
        self.flow("next")
        self.build()
        out = self.pass_reviews(self.flow("next"))
        self.assertTrue(out.startswith("DONE"), out)
        self.assertEqual(self.marks(), [])
        self.assertEqual([row["selected"] for row in self.progress()["routes"]], ["none"])


if __name__ == "__main__":
    unittest.main()
