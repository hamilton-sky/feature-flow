"""`decide` and `ask_human` steps of a version 2 Block Flow: the run pauses for a fresh role's pick or the user's,
and takes the step's default when it is unattended or has asked `max` times. Throwaway repos, spec.md's example flow."""

import importlib.util
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

from helpers import ROOT, Repo

sys.path.insert(0, str(ROOT))

from feature_flow.plan.block_modes import mode_flow

FLOW = "plans/f/flow.json"
COMMANDS = "plans/f/commands.md"
TICKET = "plans/f/tasks/01-a.md"
FAIL = "SPEC\n\n1. blocker work-01-a.txt: wrong - write it again\n\nREVIEW: FAIL\n"
PASS = "REVIEW: PASS\n"
GIVEN = "## Answer\n\nYes, that is what the spec means.\n\nANSWER: GIVEN\n"

TWICE_FAILED = {"id": "twice-failed", "type": "when", "version": 2, "at": "on_fail",
                "inputs": {"condition": {"failures": {"at_least": 2}}, "then": ["next-move"]},
                "reason": "Two failed rounds usually mean the plan, not the code."}
NEXT_MOVE = {"id": "next-move", "type": "decide", "version": 2,
             "inputs": {"by": "flow-architect", "question": "This ticket failed twice. What next?",
                        "options": [{"id": "rebuild", "label": "Build again with the findings", "then": ["build"]},
                                    {"id": "consult", "label": "Ask the product owner first",
                                     "then": ["ask-po", "build"]},
                                    {"id": "halt", "label": "Stop for the user", "then": ["stop"]}],
                        "default": "halt", "max": 1},
            "reason": "A fresh architect reads the findings and picks the cheapest way on."}
ASK_PO = {"id": "ask-po", "type": "agent", "version": 1, "inputs": {"role": "flow-po", "access": "read"},
          "reason": "Ask the product owner whether the ticket's behaviour is what the spec means."}
EXAMPLE = [TWICE_FAILED, NEXT_MOVE, ASK_PO]
CONFIRM = {"id": "confirm", "type": "ask_human", "version": 2, "at": "before_build",
           "inputs": {"question": "Build this ticket now?",
                      "options": [{"id": "go", "label": "Go on", "then": []},
                                  {"id": "hold", "label": "Hold the run", "then": ["stop"]}],
                      "default": "go", "max": 1},
           "reason": "A person may want to look before the build starts."}
RETRY_CHECK = {"id": "retry-check", "type": "when", "version": 2, "at": "before_build",
               "inputs": {"condition": {"failures": {"at_least": 1}}, "then": ["next-move"]},
               "reason": "A failed ticket gets a fresh architect's pick before it is built again."}


@unittest.skipUnless(importlib.util.find_spec("jsonschema"), "requires the optional blocks extra")
class DecideAndAskHuman(unittest.TestCase):
    def setUp(self):
        self.repo = Repo(tickets=(("01-a", "Sign in", "—"),))
        self.addCleanup(self.repo.close)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.homes = {}
        for name in ("CLAUDE_HOME", "AGENTS_HOME", "FEATURE_FLOW_HOME"):
            holder = tempfile.TemporaryDirectory()
            self.addCleanup(holder.cleanup)
            self.homes[name] = holder.name
        for folder in ("agents", "guides"):
            shutil.copytree(ROOT / folder, self.repo.path(folder))
        py = sys.executable
        self.repo.path(COMMANDS).write_text(
            "# Commands\n\nMode: careful\nBuild: `\"%s\" -c pass`\nTest: `\"%s\" -c pass`\n" % (py, py),
            encoding="utf-8")
        self.repo.commit("approve the commands")
        self.token = None
        self.env = {}

    # ---- the harness ----------------------------------------------------

    def start(self, steps, **env):
        flow = mode_flow("careful")
        flow["version"] = 2
        indexed = {step["id"]: step for step in flow["steps"]}
        for step in steps:
            if "at" in step:
                indexed["tickets"]["inputs"]["steps"].append(step["id"])
            flow["steps"].append(json.loads(json.dumps(step)))
        self.repo.path(FLOW).write_text(json.dumps(flow, indent=2) + "\n", encoding="utf-8")
        self.repo.commit("plan(f): approve flow")
        self.env = dict(env)
        code, out = self.repo.flow("start", FLOW_SCOUTS="off", **self.homes, **self.env)
        self.assertEqual(code, 0, out)
        self.token = out.split()[1]

    def flow(self, *args, want=0):
        code, out = self.repo.flow(*args, FLOW_SESSION=self.token, FLOW_SCOUTS="off", **self.homes,
                                   **{k: v for k, v in self.env.items() if k != "FLOW_AUTO"})
        self.assertEqual(code, want, out)
        return out

    def reply(self, text):
        path = Path(self.tmp.name) / "reply.md"
        path.write_text(text, encoding="utf-8")
        return str(path)

    def build(self, name="work.txt"):
        self.repo.path(name).write_text("work\n", encoding="utf-8")
        self.repo.resolve(TICKET)

    def verdict(self, text):
        self.flow("verdict", self.reply(text))
        return self.flow("next")

    def fail_twice(self):
        """Build and fail the ticket's review twice; the `next` that follows the second failure."""
        self.assertTrue(self.flow("next").startswith("BUILD "))
        self.build("a.txt")
        self.assertTrue(self.flow("next").startswith("REVIEW "))
        self.assertTrue(self.verdict(FAIL).startswith("BUILD "))
        self.build("b.txt")
        self.assertTrue(self.flow("next").startswith("REVIEW "))
        self.flow("verdict", self.reply(FAIL))
        return self.flow("next")

    def decide(self, step, text, *lane, want=0):
        return self.flow("decide", step, self.reply(text), *lane, want=want)

    # ---- a decide -------------------------------------------------------

    def test_the_second_failure_prints_decide_and_next_prints_it_again(self):
        self.start(EXAMPLE)
        out = self.fail_twice()
        self.assertEqual(out, "DECIDE flow-architect %s next-move" % TICKET)
        self.assertEqual(self.flow("next"), out)  # it waits
        self.assertEqual(self.repo.state().get("phase"), "review")  # nothing was handed out meanwhile
        pending = json.loads(self.repo.state()["block_run"])["pending"]
        self.assertEqual([(p["step"], p["ticket"], p["kind"], p["by"], p["default"], p["asked"])
                          for p in pending], [("next-move", "01", "decide", "flow-architect", "halt", 1)])
        self.assertEqual(pending[0]["options"], ["rebuild", "consult", "halt"])

    def test_the_prompt_lists_the_question_options_default_and_facts(self):
        self.start(EXAMPLE)
        self.fail_twice()
        out = self.flow("decide", "next-move", "prompt")
        self.assertIn("This ticket failed twice. What next?", out)
        for option, label in (("rebuild", "Build again with the findings"), ("consult", "Ask the product owner first"),
                              ("halt", "Stop for the user")):
            self.assertIn(option, out)
            self.assertIn(label, out)
        self.assertRegex(out, r"(?i)default[^\n]*halt")
        self.assertIn(TICKET, out)
        self.assertIn("failures", out)
        self.assertIn("DECIDE: <option id> <reason>", out)

    def test_a_valid_pick_is_recorded_and_the_next_build_follows(self):
        self.start(EXAMPLE)
        self.fail_twice()
        out = self.decide("next-move", "The plan is sound.\n\nDECIDE: rebuild Build again with the findings\n")
        self.assertEqual(out, "OK next-move rebuild")
        self.assertEqual(json.loads(self.repo.state()["block_run"])["pending"], [])
        out = self.flow("next")
        self.assertRegex(out, r"^BUILD %s 01 " % TICKET)
        self.assertIn("BLOCK-ROUTE next-move rebuild flow-architect", self.repo.log())
        row = json.loads(self.repo.state()["block_run"])["routes"][-1]
        self.assertEqual((row["step"], row["kind"], row["selected"], row["by"], row["reason"]),
                         ("next-move", "decide", "rebuild", "flow-architect", "Build again with the findings"))
        self.assertEqual(self.repo.state()["round"], "2")  # the failure was counted once

    def test_a_pick_outside_the_options_stops_until_a_valid_pick(self):
        self.start(EXAMPLE)
        self.fail_twice()
        out = self.decide("next-move", "DECIDE: teleport somewhere\n", want=1)
        self.assertTrue(out.startswith("STOP next-move: the pick teleport is not one of rebuild, consult, halt"), out)
        for _ in range(2):
            out = self.flow("next", want=1)
            self.assertEqual(out, "STOP next-move got a pick outside its options; a person answers with "
                                  "decide next-move <file>")
        self.assertEqual(self.repo.log().count("BLOCK-ROUTE next-move"), 0)
        self.assertEqual(self.decide("next-move", "DECIDE: rebuild try again\n"), "OK next-move rebuild")
        self.assertTrue(self.flow("next").startswith("BUILD "))

    def test_a_reply_without_a_pick_line_is_refused_and_changes_nothing(self):
        self.start(EXAMPLE)
        self.fail_twice()
        out = self.decide("next-move", "I think rebuild.\n", want=1)
        self.assertTrue(out.startswith("STOP "), out)
        self.assertEqual(self.flow("next"), "DECIDE flow-architect %s next-move" % TICKET)

    def test_conflicting_pick_lines_are_refused_but_repeats_and_fenced_examples_are_fine(self):
        self.start(EXAMPLE)
        self.fail_twice()
        out = self.decide("next-move", "DECIDE: rebuild now\nDECIDE: halt no\n", want=1)
        self.assertTrue(out.startswith("STOP ") and "ambiguous" in out, out)
        self.assertEqual(self.flow("next"), "DECIDE flow-architect %s next-move" % TICKET)
        text = "```\nDECIDE: halt example\n```\nDECIDE: rebuild now\nDECIDE: rebuild again\n"
        self.assertEqual(self.decide("next-move", text), "OK next-move rebuild")

    def test_a_step_that_is_not_pending_is_refused(self):
        self.start(EXAMPLE)
        self.assertTrue(self.flow("next").startswith("BUILD "))
        before = self.repo.state()
        out = self.decide("next-move", "DECIDE: rebuild now\n", want=1)
        self.assertEqual(out, "STOP no Block Flow decision next-move is pending")
        self.assertEqual(self.flow("decide", "next-move", "prompt", want=1),
                         "STOP no Block Flow decision next-move is pending")
        self.assertEqual(self.repo.state(), before)
        self.assertEqual(self.decide("nothing", "DECIDE: a b\n", want=1),
                         "STOP no Block Flow decision nothing is pending")

    def test_consult_asks_the_product_owner_and_then_builds(self):
        self.start(EXAMPLE)
        self.fail_twice()
        self.assertEqual(self.decide("next-move", "DECIDE: consult the spec is unclear\n"), "OK next-move consult")
        out = self.flow("next")
        self.assertRegex(out, r"^ASK po %s 01 [0-9a-f]{40}$" % TICKET)
        self.flow("verdict", self.reply(GIVEN))
        out = self.flow("next")
        self.assertRegex(out, r"^BUILD %s 01 " % TICKET)
        self.assertIn("BLOCK-ROUTE next-move consult flow-architect", self.repo.log())
        self.assertIn("## Consulted (po)", self.repo.path(TICKET).read_text(encoding="utf-8"))

    def test_halt_stops_the_run_for_the_user(self):
        self.start(EXAMPLE)
        self.fail_twice()
        self.assertEqual(self.decide("next-move", "DECIDE: halt the plan is wrong\n"), "OK next-move halt")
        out = self.flow("next", want=1)
        self.assertIn("stopped by Block Flow step next-move", out)
        self.assertIn("stopped by Block Flow step next-move", self.flow("next", want=1))

    def test_a_decide_under_auto_still_asks_its_role(self):
        self.start(EXAMPLE, FLOW_AUTO="1")
        self.assertEqual(self.fail_twice(), "DECIDE flow-architect %s next-move" % TICKET)

    def test_a_step_that_has_asked_max_times_takes_its_default(self):
        self.start([RETRY_CHECK, NEXT_MOVE, ASK_PO])
        self.assertTrue(self.flow("next").startswith("BUILD "))
        self.build("a.txt")
        self.assertTrue(self.flow("next").startswith("REVIEW "))
        self.flow("verdict", self.reply(FAIL))
        self.assertEqual(self.flow("next"), "DECIDE flow-architect %s next-move" % TICKET)
        self.assertEqual(self.decide("next-move", "DECIDE: rebuild again\n"), "OK next-move rebuild")
        self.assertTrue(self.flow("next").startswith("BUILD "))
        self.build("b.txt")
        self.assertTrue(self.flow("next").startswith("REVIEW "))
        self.flow("verdict", self.reply(FAIL))
        out = self.flow("next", want=1)
        self.assertIn("stopped by Block Flow step next-move", out)  # the default is halt
        self.assertIn("BLOCK-ROUTE next-move halt limit", self.repo.log())
        row = json.loads(self.repo.state()["block_run"])["routes"][-1]
        self.assertEqual((row["selected"], row["by"]), ("halt", "limit"))

    # ---- an ask_human ---------------------------------------------------

    def test_ask_human_asks_without_auto_and_records_the_users_pick(self):
        self.start([CONFIRM])
        out = self.flow("next")
        self.assertEqual(out, "ASK-HUMAN %s confirm" % TICKET)
        self.assertEqual(self.flow("next"), out)
        card = self.flow("decide", "confirm", "prompt")
        self.assertIn("Build this ticket now?", card)
        self.assertIn("go", card)
        self.assertIn("Hold the run", card)
        self.assertEqual(self.decide("confirm", "DECIDE: go the user said yes\n"), "OK confirm go")
        self.assertIn("BLOCK-ROUTE confirm go user", self.repo.log())
        self.assertRegex(self.flow("next"), r"^BUILD %s 01 " % TICKET)

    def test_ask_human_takes_its_default_under_auto(self):
        self.start([CONFIRM], FLOW_AUTO="1")
        self.assertRegex(self.flow("next"), r"^BUILD %s 01 " % TICKET)
        self.assertIn("BLOCK-ROUTE confirm go default", self.repo.log())
        row = json.loads(self.repo.state()["block_run"])["routes"][-1]
        self.assertEqual((row["kind"], row["selected"], row["by"]), ("ask_human", "go", "default"))
        self.assertEqual(json.loads(self.repo.state()["block_run"])["pending"], [])

    def test_a_user_pick_that_stops_the_run_stops_it(self):
        self.start([CONFIRM])
        self.flow("next")
        self.assertEqual(self.decide("confirm", "DECIDE: hold not yet\n"), "OK confirm hold")
        self.assertIn("stopped by Block Flow step confirm", self.flow("next", want=1))

    # ---- a lane ---------------------------------------------------------

    def test_a_decision_in_a_lane_carries_the_lane_word(self):
        self.start([CONFIRM], FLOW_LANES="2")
        out = self.flow("next")
        self.assertEqual(out, "ASK-HUMAN %s confirm 1" % TICKET)
        self.assertEqual(self.flow("next"), out)
        self.assertIn("Build this ticket now?", self.flow("decide", "confirm", "prompt", "1"))
        self.assertEqual(self.flow("decide", "confirm", "prompt", "2", want=1),
                         "STOP no Block Flow decision confirm is pending")
        self.assertEqual(self.decide("confirm", "DECIDE: go fine\n", "1"), "OK confirm go")
        self.assertRegex(self.flow("next"), r"^BUILD %s 01 [0-9a-f]{40} 1$" % TICKET)


if __name__ == "__main__":
    unittest.main()
