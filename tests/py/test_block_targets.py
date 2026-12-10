"""Route targets that need a later phase: an extra review of a ticket and a consult, both through the phases that
exist (REVIEW and ASK lines), driving throwaway repos with spec.md's example flow."""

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
PASS = "REVIEW: PASS\n"
FAIL = "REVIEW: FAIL\n\n- [blocker] the login trusts the caller (rule: no rule)\n"
GIVEN = "## Answer\n\nKeep the sign-in as the spec says.\n\nANSWER: GIVEN\n"
USER = "## Answer\n\nOnly the user can pick.\n\nANSWER: USER\n"

AUTH_TOUCH = {"id": "auth-touch", "type": "when", "version": 2, "at": "after_review",
              "inputs": {"condition": {"touches": "src/auth/"}, "then": ["security-review"]},
              "reason": "Sign-in code gets a security review even at level 2."}
SECURITY_REVIEW = {"id": "security-review", "type": "review", "version": 2,
                   "inputs": {"reviewers": 1, "rounds": 2, "on_fail": "build", "scope": "ticket",
                              "specialty": "security"},
                   "reason": "Probe the sign-in change as a hostile caller."}
ASK_PO = {"id": "ask-po", "type": "agent", "version": 1, "inputs": {"role": "flow-po", "access": "read"},
          "reason": "Ask the product owner whether the ticket's behaviour is what the spec means."}


def consult_when(at):
    return {"id": "ask-first", "type": "when", "version": 2, "at": at,
            "inputs": {"condition": {"touches": "src/auth/"}, "then": ["ask-po"]},
            "reason": "Sign-in code is checked with the product owner."}


@unittest.skipUnless(importlib.util.find_spec("jsonschema"), "requires the optional blocks extra")
class RouteTargets(unittest.TestCase):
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
        for folder in ("agents", "guides"):  # the prompts read the roles and guides beside the repo
            shutil.copytree(ROOT / folder, self.repo.path(folder))
        py = sys.executable
        self.repo.path(COMMANDS).write_text(
            "# Commands\n\nMode: careful\nBuild: `\"%s\" -c pass`\nTest: `\"%s\" -c pass`\n" % (py, py),
            encoding="utf-8")
        self.repo.commit("approve the commands")
        self.token = None

    # ---- the harness ----------------------------------------------------

    def start(self, *steps):
        flow = mode_flow("careful")
        flow["version"] = 2
        indexed = {step["id"]: step for step in flow["steps"]}
        for step in steps:
            if "at" in step:
                indexed["tickets"]["inputs"]["steps"].append(step["id"])
            flow["steps"].append(step)
        self.repo.path(FLOW).write_text(json.dumps(flow, indent=2) + "\n", encoding="utf-8")
        self.repo.commit("plan(f): approve flow")
        code, out = self.repo.flow("start")
        self.assertEqual(code, 0, out)
        self.token = out.split()[1]

    def flow(self, *args, want=0):
        code, out = self.repo.flow(*args, FLOW_SESSION=self.token, FLOW_SCOUTS="off", **self.homes)
        self.assertEqual(code, want, out)
        return out

    def build(self, files=None):
        for name, text in (files or {}).items():
            path = self.repo.path(name)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        self.repo.resolve(TICKET)

    def reply(self, text):
        path = Path(self.tmp.name) / "reply.md"
        path.write_text(text, encoding="utf-8")
        return str(path)

    def verdict(self, text):
        self.flow("verdict", self.reply(text))
        return self.flow("next")

    def normal_reviews(self, out, count=2):
        """Pass the ticket's own reviews (the careful template's two, one after a rework); the line that follows."""
        for _ in range(count):
            self.assertTrue(out.startswith("REVIEW "), out)
            self.assertNotIn("Trust boundaries", self.flow("prompt"))
            out = self.verdict(PASS)
        return out

    def done(self):
        return json.loads(self.repo.state().get("block_done", "{}"))

    # ---- an extra review ------------------------------------------------

    def test_touching_src_auth_adds_one_review_with_the_security_focus(self):
        self.start(AUTH_TOUCH, SECURITY_REVIEW)
        self.assertTrue(self.flow("next").startswith("BUILD "))
        self.build({"src/auth/login.py": "def login():\n    return True\n"})
        out = self.normal_reviews(self.flow("next"))
        self.assertRegex(out, r"^REVIEW %s 01 [0-9a-f]{40}$" % TICKET)
        prompt = self.flow("prompt")
        self.assertIn("Specialty focus: security", prompt)
        self.assertIn("Trust boundaries", prompt)
        self.assertIn("security-review", prompt)
        self.assertIn("Probe the sign-in change as a hostile caller.", prompt)
        out = self.verdict(PASS)
        self.assertTrue(out.startswith("REVIEW plans/f all "), out)  # the ticket is resolved: the feature review
        self.assertIn("BLOCK-ROUTE auth-touch then script", self.repo.log())

    def test_a_ticket_that_does_not_touch_it_has_no_extra_review(self):
        self.start(AUTH_TOUCH, SECURITY_REVIEW)
        self.flow("next")
        self.build({"docs/a.md": "text\n"})
        out = self.normal_reviews(self.flow("next"))
        self.assertTrue(out.startswith("REVIEW plans/f all "), out)  # no extra review of the ticket
        self.assertIn("BLOCK-ROUTE auth-touch none script", self.repo.log())

    def test_a_failed_extra_review_sends_the_ticket_back_with_the_findings(self):
        self.start(AUTH_TOUCH, SECURITY_REVIEW)
        self.flow("next")
        self.build({"src/auth/login.py": "def login():\n    return True\n"})
        out = self.normal_reviews(self.flow("next"))
        self.assertRegex(out, r"^REVIEW %s 01 " % TICKET)
        out = self.verdict(FAIL)
        self.assertTrue(out.startswith("BUILD "), out)
        text = self.repo.path(TICKET).read_text(encoding="utf-8")
        self.assertIn("Status: open", text)
        self.assertIn("the login trusts the caller", text)
        self.assertEqual(self.done()["01:security-review"]["outcome"], "fail")

    def test_the_run_stops_after_the_rounds_of_the_step(self):
        step = json.loads(json.dumps(SECURITY_REVIEW))
        step["inputs"]["rounds"] = 1
        self.start(AUTH_TOUCH, step)
        self.flow("next")
        self.build({"src/auth/login.py": "def login():\n    return True\n"})
        out = self.normal_reviews(self.flow("next"))
        self.assertTrue(self.verdict(FAIL).startswith("BUILD "))
        self.build({"src/auth/login.py": "def login():\n    return False\n"})
        out = self.normal_reviews(self.flow("next"), 1)
        self.assertRegex(out, r"^REVIEW %s 01 " % TICKET)
        self.flow("verdict", self.reply(FAIL))
        stop = self.flow("next", want=1)
        self.assertIn("security-review", stop)

    def test_a_review_that_hangs_before_the_reviews_stops_with_a_reason(self):
        early = dict(AUTH_TOUCH, id="early", at="after_build")
        self.start(early, dict(SECURITY_REVIEW, id="security-review"))
        self.flow("next")
        self.build({"src/auth/login.py": "x = 1\n"})
        out = self.flow("next", want=1)
        self.assertIn("security-review", out)
        self.assertIn("after_review", out)

    # ---- a consult ------------------------------------------------------

    def test_a_consult_prints_ask_records_given_and_the_next_build_carries_it(self):
        self.start(consult_when("after_build"), ASK_PO)
        self.flow("next")
        self.build({"src/auth/login.py": "x = 1\n"})
        out = self.flow("next")
        self.assertRegex(out, r"^ASK po %s 01 [0-9a-f]{40}$" % TICKET)
        self.assertIn("Ask the product owner whether the ticket's behaviour is what the spec means.",
                      self.flow("prompt"))
        out = self.verdict(GIVEN)
        self.assertTrue(out.startswith("BUILD "), out)
        text = self.repo.path(TICKET).read_text(encoding="utf-8")
        self.assertIn("## Consulted (po)", text)
        self.assertIn("Keep the sign-in as the spec says.", text)
        self.assertEqual(self.done()["01:ask-po"]["outcome"], "given")
        self.build({"src/auth/more.py": "y = 1\n"})
        out = self.flow("next")  # the answer is recorded for this round: it is not asked again
        self.assertTrue(out.startswith("REVIEW "), out)

    def test_a_consult_that_answers_user_goes_to_the_user(self):
        self.start(consult_when("after_review"), ASK_PO)
        self.flow("next")
        self.build({"src/auth/login.py": "x = 1\n"})
        out = self.normal_reviews(self.flow("next"))
        self.assertTrue(out.startswith("ASK po "), out)
        self.flow("verdict", self.reply(USER))
        stop = self.flow("next", want=1)
        self.assertIn("asks you", stop)
        self.assertIn("## Ask: user", self.repo.path(TICKET).read_text(encoding="utf-8"))
        self.assertEqual(self.done()["01:ask-po"]["outcome"], "user")

    def test_a_consult_that_escalates_to_the_user_leaves_no_parked_route(self):
        self.start(consult_when("after_build"), ASK_PO)
        self.flow("next")
        for round_ in range(2):  # the same question asked in two rounds, both answered
            self.build({"src/auth/r%d.py" % round_: "x = 1\n"})
            self.assertTrue(self.flow("next").startswith("ASK po "))
            self.assertTrue(self.verdict(GIVEN).startswith("BUILD "))
            self.build({"src/auth/s%d.py" % round_: "x = 1\n"})
            out = self.flow("next")
            self.assertTrue(out.startswith("REVIEW "), out)
            self.assertTrue(self.verdict(FAIL).startswith("BUILD "))
        self.build({"src/auth/last.py": "x = 1\n"})
        stop = self.flow("next", want=1)  # the third ask of the same question goes to the user
        self.assertIn("asks you", stop)
        state = self.repo.state()
        self.assertFalse(state.get("block_todo"))
        self.assertFalse(state.get("block_consult"))

    def test_a_routed_review_with_an_on_fail_other_than_build_or_stop_is_refused_at_start(self):
        step = json.loads(json.dumps(SECURITY_REVIEW))
        step["inputs"]["on_fail"] = "review-spec"
        flow = mode_flow("careful")
        flow["version"] = 2
        flow["steps"] += [AUTH_TOUCH, step]
        self.repo.path(FLOW).write_text(json.dumps(flow, indent=2) + "\n", encoding="utf-8")
        self.repo.commit("plan(f): approve flow")
        code, out = self.repo.flow("start")
        self.assertEqual(code, 1, out)
        self.assertIn("on_fail", out)


if __name__ == "__main__":
    unittest.main()
