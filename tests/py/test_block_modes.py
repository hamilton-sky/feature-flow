"""Compare the authored modes with the unchanged conductor in isolated repos."""

import importlib.util
import re
import sys
import unittest

from helpers import ROOT
from test_golden import PASS, PYTHON, Session

sys.path.insert(0, str(ROOT))
from feature_flow.conductor.settings import Settings
from feature_flow.pages import brainstorm_page, flow_page
from feature_flow.plan.block_catalog import validate_flow
from feature_flow.plan.block_modes import mode_flow


def index(mode):
    return {step["id"]: step for step in mode_flow(mode)["steps"]}


def events(repo):
    return [tuple(line.split(",", 2)[1:]) for line in repo.log().splitlines()]


def project_ticket(flow, level, full):
    """Project the immediate review handoffs of a serial ticket."""
    if "ticket-review" in flow:
        reviewers = flow["ticket-review"]["inputs"]["reviewers"]
    else:
        condition = flow["boundary"]["inputs"]["condition"]
        if level != condition["level"]:
            return []
        style = flow["review-style"]["inputs"]
        branch = "then" if full and style["condition"] == {"ticket_field": "Review", "equals": "full"} else "otherwise"
        selected = [flow[name] for name in style[branch]]
        return [step["inputs"].get("limit", 1) for step in selected]
    return [1, 1] if full else [reviewers]


class ModeEquivalence(unittest.TestCase):
    @unittest.skipUnless(importlib.util.find_spec("jsonschema"), "requires the optional blocks extra")
    def test_all_modes_are_valid_version_one_flows(self):
        for mode in ("fix", "small", "feature", "careful", "explore"):
            with self.subTest(mode=mode):
                flow = mode_flow(mode)
                self.assertEqual(flow["flow"], mode)
                self.assertEqual(validate_flow(flow), {"valid": True, "checks": ["schema", "local_graph"], "issues": []})

    def test_an_unknown_mode_is_rejected(self):
        with self.assertRaises(ValueError):
            mode_flow("unknown")

    def test_planners_can_write_the_draft_and_plan_reviews_are_read_only(self):
        for mode in ("small", "feature", "careful", "explore"):
            flow = index(mode)
            for name in ("feature-planning", "careful-planning") if mode == "explore" else ("plan",):
                self.assertEqual(flow[name]["inputs"]["access"], "workspace")
            if mode in ("feature", "careful"):
                self.assertEqual(flow["plan-review"]["inputs"]["access"], "read")
        self.assertNotIn("plan-review", index("small"))

    def scenario(self, mode, cases, commands=""):
        plan = []
        for i, (level, full, _) in enumerate(cases, 1):
            header = ["Touches: work/"]
            if level:
                header.append("Level: %d" % level)
            if full:
                header.append("Review: full")
            plan.append(("%02d-ticket" % i, "Ticket %d" % i, "—" if i == 1 else "%02d" % (i - 1), header))
        return Session(self, plan, commands=f"Mode: {mode}\nSensitive: work/sensitive/\n{commands}",
                       FLOW_INTERNAL="0")

    def drive(self, session, cases):
        """Observe CLI handoffs and the conductor's selected reviewer prompts."""
        session.start()
        handoffs = []
        for _ in range(45):
            rc, out = session.call("next")
            self.assertEqual(rc, 0, out)
            word, *fields = out.split()
            if word == "DONE":
                return handoffs
            if word == "HANDOFF":
                handoffs.append(("handoff",))
                session.start()
                continue
            path, number, *_ = fields
            if word == "BUILD":
                handoffs.append(("build", number))
                sensitive = cases[int(number) - 1][2]
                folder = "work/sensitive" if sensitive else "work"
                session.build(path, {f"{folder}/{number}.txt": "built\n"})
            else:
                self.assertEqual(word, "REVIEW", out)
                rc, prompt = session.call("prompt")
                self.assertEqual(rc, 0, prompt)
                count = 1 + prompt.count("=== SECOND REVIEWER ===")
                handoffs.append(("review", number, count))
                self.assertEqual(session.verdict((PASS, PASS) if count == 2 else PASS), (0, "OK"))
        self.fail(f"Conductor did not finish: {handoffs}")

    def check_projection(self, mode, cases, quick=False):
        command = f'Quick: `{PYTHON} -c "pass"`\n' if quick else ""
        session = self.scenario(mode, cases, command)
        actual = self.drive(session, cases)
        flow = index(mode)
        ticket_steps = [flow[name] for name in flow["tickets"]["inputs"]["steps"]]
        batch = next((step for step in ticket_steps if step["type"] == "gate"
                      and step["inputs"]["cadence"] == "batch"), None)
        if batch:
            self.assertIn("boundary", batch["needs"])
        batch_reviewers = [step for step in ticket_steps if step["type"] == "agent"
                           and step["inputs"]["role"] == "ticket-reviewer"
                           and batch and batch["id"] in step.get("needs", [])]
        feature_review = flow.get("feature-review")
        final_gate = next((flow[name] for name in feature_review["needs"] if flow[name]["type"] == "gate"),
                          None) if feature_review else None
        if final_gate:
            self.assertEqual(final_gate["inputs"]["cadence"], "end")
            self.assertIn("tickets", final_gate["needs"])
            self.assertNotIn(final_gate, ticket_steps)
        reviewed = deferred = 0
        expected = []
        full_gates = []
        handoff_after = int(re.search(r"hand off after (\d+) tickets", flow["tickets"]["reason"])[1])
        ticket_ids_to_recheck = set()
        for i, (level, full, sensitive) in enumerate(cases, 1):
            if i > 1 and (i - 1) % handoff_after == 0:
                expected.append(("handoff",))
            number = "%02d" % i
            expected.append(("build", number))
            passes = project_ticket(flow, 3 if sensitive or full else level, full)
            if passes:
                if i < len(cases):
                    ticket_ids_to_recheck.add(number)
                reviewed += 1
                full_gates.append(number)
                expected.extend(("review", number, size) for size in passes)
            else:
                deferred += 1
            if batch and deferred == batch["inputs"]["batch_size"]:
                full_gates.append("all")
                if batch_reviewers:
                    expected.append(("review", "all", len(batch_reviewers)))
                if i < len(cases):
                    ticket_ids_to_recheck.update("%02d" % n for n in range(1, i + 1))
                reviewed = deferred = 0
        if deferred and final_gate:
            full_gates.append("all")
        if feature_review and (deferred or reviewed and "base-gate" in flow):
            expected.append(("review", "all", feature_review["inputs"]["reviewers"]))

        self.assertEqual(actual, expected)
        log = events(session.repo)
        ticket_ids = ["%02d" % n for n in range(1, len(cases) + 1)]
        self.assertEqual([num for num, event in log if event == "GATE-FULL"], full_gates)
        self.assertEqual([num for num, event in log if event == "GATE-QUICK"],
                         ticket_ids if quick and "quick-gate" in flow else [])
        self.assertEqual(sum(event == "BASE-GATE-PASS" for _, event in log), int("base-gate" in flow))
        checks = {"floor-guard": "GUARD-PASS", "footprint": "FOOTPRINT-PASS", "done-when": "DONEWHEN-PASS"}
        for name, event in checks.items():
            projected = name in flow or any(name in gate["inputs"]["checks"] for gate in (batch, final_gate) if gate)
            expected = ticket_ids if projected else []
            if name == "done-when" and projected:
                expected = expected + sorted(ticket_ids_to_recheck)
            self.assertCountEqual([num for num, seen in log if seen == event], expected)
        return log

    def test_fix_uses_an_immediate_single_review_and_full_final_ticket_gate(self):
        self.check_projection("fix", [(2, False, False)])

    def test_small_defers_low_and_legacy_levels_but_keeps_a_sensitive_ticket_review(self):
        log = self.check_projection("small", [(0, False, False), (2, False, False), (2, False, True)], quick=True)
        self.assertEqual([num for num, event in log if event == "REVIEW-DEFERRED"], ["01", "02"])
        self.assertIn(("03", "LEVEL-3"), log)

    def test_feature_runs_one_quick_gate_per_build_and_keeps_its_checkpoint(self):
        self.check_projection("feature", [(2, False, False)] * 3, quick=True)

    def test_feature_checkpoints_three_deferred_tickets_and_reviews_the_rest_at_the_end(self):
        self.check_projection("feature", [(2, False, False), (1, False, False), (2, False, False),
                                          (2, False, True), (2, False, False)])

    def test_careful_pairs_serial_review_preserves_full_review_and_hands_off_after_three(self):
        self.check_projection("careful", [(2, False, False), (2, True, False), (3, False, False),
                                          (2, False, False)], quick=True)

    def test_careful_auto_lanes_cap_width_and_use_one_reviewer(self):
        flow = index("careful")
        tickets = flow["tickets"]["inputs"]
        self.assertEqual(tickets["lanes"], "auto")
        plan = [(f"{num:02d}-ticket", f"Ticket {num}", "—", ["Level: 2", f"Touches: work{num}/"])
                for num in range(1, 4)]
        session = Session(self, plan, commands="Mode: careful\nLanes: auto\n", FLOW_INTERNAL="0")
        session.start()
        for _ in range(tickets["max_lanes"]):
            rc, line = session.call("next")
            self.assertEqual((rc, line.split()[0]), (0, "BUILD"))
        self.assertEqual(session.call("next"), (0, "WAIT 1,2"))
        session.build("plans/f/tasks/01-ticket.md", {"work1/01.txt": "built\n"}, lane="1")
        rc, review = session.call("next", "1")
        self.assertEqual((rc, review.split()[0]), (0, "REVIEW"))
        rc, prompt = session.call("prompt", "1")
        self.assertEqual(rc, 0, prompt)
        self.assertNotIn("=== SECOND REVIEWER ===", prompt)
        self.assertIn("A lane uses one reviewer", flow["ticket-review"]["reason"])

    def test_careful_stops_before_build_on_a_red_base(self):
        flow = index("careful")
        self.assertIn("base-gate", flow["tickets"]["needs"])
        session = self.scenario("careful", [(2, False, False)])
        path = session.repo.path("plans/f/commands.md")
        content = path.read_text(encoding="utf-8")
        path.write_text(re.sub(r"(?m)^Test: .*?$", lambda _: f'Test: `{PYTHON} -c "exit(1)"`', content),
                        encoding="utf-8")
        session.repo.commit("plan: failing base")
        session.start()
        rc, line = session.call("next")
        self.assertEqual(rc, 1, line)
        self.assertTrue(line.startswith("STOP the gate fails before any ticket"), line)
        self.assertEqual([event for _, event in events(session.repo) if event in ("BASE-GATE-FAIL", "BUILD")],
                         ["BASE-GATE-FAIL"])

    def test_small_unsafe_gate_override_still_enforces_floor_before_any_review(self):
        flow = index("small")
        scope = flow["tickets"]["inputs"]["steps"]
        self.assertLess(scope.index("floor-guard"), scope.index("boundary"))
        cases = [(2, False, False)]
        session = self.scenario("small", cases, "Gate: off unsafe\n")
        session.start()
        rc, handoff = session.call("next")
        self.assertEqual((rc, handoff.split()[0]), (0, "BUILD"))
        path = handoff.split()[1]
        session.build(path, {"work/01.txt": "built\n", "pytest.ini": "[pytest]\n"})
        rc, retry = session.call("next")
        self.assertEqual((rc, retry.split()[0]), (0, "BUILD"))
        log = events(session.repo)
        self.assertIn(("01", "GUARD-FAIL"), log)
        self.assertFalse(any(event.startswith(("REVIEW", "GATE-FULL", "GATE-QUICK")) for _, event in log))
        session.repo.path("pytest.ini").unlink()
        session.build(path, {"work/01.txt": "rebuilt\n"})
        rc, review = session.call("next")
        self.assertEqual((rc, review.split()[0], review.split()[2]), (0, "REVIEW", "01"))

    def test_old_profile_headers_and_unmarked_plans_keep_the_build_defaults(self):
        for header, mode in (("Profile: fast", "small"), ("Profile: standard", "feature"),
                             ("Profile: normal", "fix"), ("", "fix"), ("Mode: explore", "feature")):
            with self.subTest(header=header):
                session = self.scenario("fix", [(2, False, False)])
                path = session.repo.path("plans/f/commands.md")
                path.write_text(path.read_text(encoding="utf-8").replace("Mode: fix", header), encoding="utf-8")
                settings = Settings.load("f", {"FLOW_DIR": str(path.parents[1])})
                flow = index(mode)
                inputs = flow.get("checkpoint", flow.get("ticket-gate"))["inputs"]
                cadence = {"each": 1, "end": 0, "batch": inputs.get("batch_size")}
                self.assertEqual(settings.gate_every, cadence[inputs["cadence"]])
                self.assertEqual(settings.base_gate, "base-gate" in flow)
                handoff = int(re.search(r"hand off after (\d+) tickets", flow["tickets"]["reason"])[1])
                self.assertEqual(settings.session_limit("person"), handoff)
                self.assertEqual(settings.session_limit("agent"), 0)

    def test_explore_describes_the_existing_guided_stop_and_next_mode(self):
        flow = index("explore")
        text = "# Brainstorm\n\nMode: explore\nType: explore\n\n## Idea\n\nTry it.\n"
        page = flow_page.document(brainstorm_page.document(text, "f"), text, {})
        mode = next(choice for section in page["sections"] for choice in section.get("choices", [])
                    if choice["key"] == "mode")
        self.assertEqual([option["id"] for option in flow["setup"]["inputs"]["options"]],
                         [option["value"] for option in mode["options"]])
        self.assertEqual(mode["value"], "feature")
        for choice in ("feature", "careful"):
            updated, _ = flow_page.apply_picks(text, {"mode": choice}, {})
            self.assertIn(f"Mode: {choice}", updated)
            guard = flow[f"{choice}-on-go"]["inputs"]
            self.assertIn({"decision": "setup", "choice": choice}, guard["condition"]["all"])
            self.assertIn({"decision": "go-no-go", "choice": "go"}, guard["condition"]["all"])
            self.assertEqual(flow[guard["then"][0]]["inputs"]["role"], "feature-planner")
        rejected = text + "\n## Verdict\n\nNo-go.\n"
        page = flow_page.document(brainstorm_page.document(rejected, "f"), rejected, {})
        self.assertEqual([step["name"] for step in page["steps"]], ["Style", "Team", "Options"])
        self.assertFalse(any(step["type"] == "for_each_ticket" for step in flow.values()))


if __name__ == "__main__":
    unittest.main()
