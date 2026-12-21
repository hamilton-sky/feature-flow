"""Lifecycle trace: evidence for each of the 17 delivery checkpoints, per route, on the unmodified engine.

Why this exists. A later refactor must keep today's behavior. This module pins it from the outside: it drives the
real entry points (`python -m feature_flow run|status|retro|publish ...` and scripts/flow.py) in disposable git
repositories with a fake launcher (`fake:<script>`), then asserts what each checkpoint of docs/managed-delivery.md
("The 17 phases") left behind: JSON on stdout, the process exit, private state, exports, the conductor log and the
agent roles the fake launcher was started as. Nothing here touches the network, a model provider or a real project.
The scenarios live in lifecycle_scenarios.py, shared with tests/trace_capture.py (the before/after diff tool).
Each scenario runs once per process; the tests below assert on the cached records.

Checkpoints (docs/managed-delivery.md): 1 intake, 2 preflight and recovery, 3 route, 4 work path, 5 plan and plan
review, 6 exact approval, 7 verification preparation, 8 schedule, 9 build, 10 ticket verification, 11 review,
12 whole delivery, 13 pause and recovery, 14 decision, 15 persistence, 16 reports (Retro and JSON), 17 receipt.

Per-route table, asserted by RouteTable (every route lists all 17 checkpoints, a skip always has a reason, and the
evidence tests below check the runs and the absences). RUN means the engine performs it on that route; SKIP is a
deliberate omission, with the reason.

  cp  checkpoint        quick     explore   fix       small     feature   careful
  1   intake            run       run       run       run       run       run
  2   preflight/recov.  run       run       run       run       run       run
  3   route             run       run       run       run       run       run
  4   work path         run       run       run       run       run       run
  5   plan + review     SKIP      SKIP      run (1)   run (2)   run       run
  6   exact approval    SKIP      SKIP      run       run       run       run
  7   verification prep SKIP      SKIP      run (3)   SKIP      run (4)   run (5)
  8   schedule          SKIP      SKIP      run       run       run       run
  9   build             run       SKIP      run       run       run       run
  10  ticket checks     run (6)   SKIP      run       run       run       run
  11  review            SKIP      SKIP      run       run (7)   run       run (8)
  12  whole delivery    SKIP      SKIP      run       run       run       run
  13  pause/handoff     SKIP      SKIP      run       run       run       run
  14  decision          run       run       run       run       run       run
  15  persistence       run       run       run       run       run       run
  16  reports           run (9)   run       run       run       run       run
  17  receipt           run (10)  SKIP      run       run       run       run

  (1) a fix is exactly one ticket; two tickets escalate (exit 11).    (2) the planner skips the separate plan review.
  (3) the test-first ticket needs a failing test commit.              (4) the base gate runs before the first build.
  (5) acceptance tests are written first by the tester.               (6) project checks only, on the resulting revision.
  (7) one review of the whole feature at the end.                     (8) two reviewers on every ticket.
  (9) outcome.json, retro.json and retro.md only; status.json and report.txt come with a driver handoff.
  (10) `publish --quick-file` for the exact allowed files.

Quick ROUTING versus a Quick CHECK. "Quick" as a route (`selected_route: quick`, strategy `direct`) means the engine
edits a few allowed files directly and verifies the resulting revision: no plan, no digest, no reviewer. The
`Quick:` line of commands.md is a different thing: a fast project command that a planned run uses as the gate
between tickets (GATE-QUICK) while the full Test (GATE-FULL) waits for the last ticket or a checkpoint. A planned run
with a `Quick:` line keeps `selected_route` legacy/small/feature/careful and `strategy` planned; a direct Quick run
needs no `Quick:` line. QuickVersusQuick below asserts both and that the line never changes the route.

Offline limits (nearest seam used, and why):
- Fix, Explore and Careful: the fake CLI launcher cannot play a test-first builder, a tester that writes failing
  acceptance tests or two lanes, so a full `run --plan` delivery stops short of DONE for them. Attempted, stops at:
  Careful through `run` stops at checkpoint 7 with `acceptance_inconclusive` (exit 12, the tester wrote nothing),
  asserted as such. Fix through `run` is validated only up to the approval preview (one `Type: fix`, test-first
  ticket with a reproduction check; anything else is exit 11 or 12). Their complete sessions, checkpoints 7 to 12
  and DONE, are evidenced one level down, through scripts/flow.py with the golden-flow scenarios (EngineSeam).
- Checkpoint 13's time limit (exit 14, WAKE time) needs FLOW_DRIVE_MINUTES of at least one real minute; it is
  covered at the Driver seam (out_of_time raises Wake("time"), in a temp folder) plus the exit-code table. The
  ticket limit (exit 15) is run for real. Usage limit (13), launcher unavailable (16), external assignment (17) and
  waiting (18) are asserted from the exit-code table; test_run_drive.py runs the external-assignment path for real.
- Checkpoint 17 stops short of `--draft` (GitHub). test_publish.py mocks `gh`; here only the verify-only path runs.
- The headless planning path (task without a plan: scouts, planner, independent plan review, draft approval) runs
  for real for the Feature route with the PREPARE fake of test_run_planning.py.
- Windows and Linux are untested (this was written and run on macOS only).

Findings pinned here as current behavior (not endorsed; a refactor that "fixes" them should change this file on
purpose): (1) `DONE` is not logged exactly once per delivery. A repeated `next` after completion and a no-op
`run --resume` of a completed delivery each re-log `DONE <same revision>`; no ticket is rebuilt, re-verified or
resolved again. (2) A direct (Quick) delivery has no ticket graph: `status <f> --json` exits 2. (3) A `Quick:` line
in a direct run replaces `Test` in `verification.checks`.
"""

import json
import sys
import tempfile
import unittest
from pathlib import Path

import helpers
import lifecycle_scenarios as lab

sys.path.insert(0, str(helpers.ROOT))
from feature_flow.commands import drive, drive_result  # noqa: E402
from feature_flow.conductor import plan_steps  # noqa: E402

RUN, SKIP = "run", "skip"
CHECKPOINTS = {1: "intake", 2: "preflight and recovery", 3: "route", 4: "work path", 5: "plan and plan review",
               6: "exact approval", 7: "verification preparation", 8: "schedule", 9: "build",
               10: "ticket verification", 11: "review", 12: "whole delivery", 13: "pause and recovery",
               14: "decision", 15: "persistence", 16: "reports", 17: "receipt"}

PLANNED_ALL = {1: RUN, 2: RUN, 3: RUN, 4: RUN, 5: RUN, 6: RUN, 7: RUN, 8: RUN, 9: RUN, 10: RUN, 11: RUN, 12: RUN,
               13: RUN, 14: RUN, 15: RUN, 16: RUN, 17: RUN}
DISCOVERY = "discovery stops for a decision (exit 10) before any plan, build or check"
ROUTES = {
    "quick": {5: (SKIP, "no plan: a Quick edit is bound to its allowed file list"),
              6: (SKIP, "no digest: the allowed scope and the checkout are the authority"),
              7: (SKIP, "no tester, no base gate for a direct edit"),
              8: (SKIP, "no ticket graph"),
              11: (SKIP, "review is not_applicable for a scoped edit"),
              12: (SKIP, "scoped_success only, delivery_accepted stays null"),
              13: (SKIP, "no ticket or time limit: one bounded edit")},
    "explore": {n: (SKIP, DISCOVERY) for n in range(5, 14)},
    "fix": {7: (RUN, "test-first ticket needs a failing test commit")},
    "small": {7: (SKIP, "no acceptance tests, no base gate: the last ticket's check bar is enough"),
              11: (RUN, "one review of the whole feature at the end")},
    "feature": {7: (RUN, "base gate before the first build")},
    "careful": {7: (RUN, "tester writes acceptance tests first"),
                11: (RUN, "two reviewers on every ticket")},
}
ROUTES["explore"][17] = (SKIP, "no completed delivery to receipt")
ROUTES["explore"][9] = (SKIP, DISCOVERY)
ROUTES["explore"][10] = (SKIP, DISCOVERY)


def table(route):
    """{checkpoint: (RUN|SKIP, note)} for a route, defaults filled in."""
    base = {n: (RUN, "") for n in CHECKPOINTS}
    if route == "quick":
        base[10] = (RUN, "project checks only, on the resulting revision")
        base[9] = (RUN, "the builder commits the edit")
        base[16] = (RUN, "outcome.json, retro.json and retro.md")
        base[17] = (RUN, "publish --quick-file")
    if route == "explore":
        base.update({n: (RUN, "") for n in (1, 2, 3, 4, 14, 15, 16)})
    base.update(ROUTES[route])
    return base


def rec(name):
    return lab.get(name)


def setUpModule():
    lab.prefetch()  # every scenario once, four at a time; the tests only read the cached records


def tearDownModule():
    lab.close()


def final(record, step):
    return record.get(step)["json"]


def log_rows(text):
    """[(ticket column, event name, rest of line)] of a conductor log."""
    rows = []
    for line in text.splitlines():
        parts = line.split(",", 2)
        if len(parts) == 3:
            words = parts[2].split(None, 1)
            rows.append((parts[1], words[0], words[1] if len(words) > 1 else ""))
    return rows


class RouteTable(unittest.TestCase):
    def test_every_route_lists_all_17_checkpoints_and_every_skip_has_a_reason(self):
        for route in ROUTES:
            with self.subTest(route=route):
                rows = table(route)
                self.assertEqual(sorted(rows), sorted(CHECKPOINTS))
                for number, (kind, note) in rows.items():
                    self.assertIn(kind, (RUN, SKIP))
                    if kind == SKIP:
                        self.assertTrue(note, "checkpoint %d of %s is skipped without a reason" % (number, route))

    def test_plan_review_step_belongs_to_the_routes_that_run_it(self):
        # checkpoint 5: the pre-plan steps are the mode's own (conductor/plan_steps.py, a pure function)
        for mode in ("small", "fix", "feature", "careful", "explore"):
            steps = plan_steps.plan_steps(mode)
            with self.subTest(mode=mode):
                self.assertEqual("STEP plan-review agent" in steps, table(mode)[5][0] == RUN and mode in
                                 ("feature", "careful"), steps)

    def test_skipped_checkpoints_are_real_absences_for_quick(self):
        quick = rec("direct_quick")
        run = final(quick, "run")
        for key in ("approval_digest", "driver", "driver_result", "approved_scope", "delivery_base", "evidence"):
            self.assertNotIn(key, run, "Quick has no %s" % key)
        self.assertEqual(run["strategy"], "direct")
        self.assertEqual(run["outcome"]["review"], "not_applicable")
        self.assertIsNone(run["outcome"]["delivery_accepted"])
        self.assertTrue(run["outcome"]["scoped_success"])
        self.assertEqual(run["driver_agent_calls"], 0)
        names = quick.facts["state_files"]
        self.assertFalse([n for n in names if n.startswith(("flow-", "result-", "session-", "spawn-"))], names)
        self.assertNotIn("export/status.json", quick.files)
        self.assertNotIn("export/report.txt", quick.files)

    def test_skipped_checkpoints_are_real_absences_for_explore(self):
        explore = final(rec("direct_routes"), "explore_run")
        self.assertEqual((explore["status"], explore["exit_code"], explore["strategy"]),
                         ("clarification_required", 10, "discovery"))
        self.assertEqual((explore["agent_calls"], explore["requested_route"]), (0, "explore"))
        for key in ("approval_digest", "driver", "head", "verification", "evidence"):
            self.assertNotIn(key, explore)
        self.assertFalse(explore["outcome"]["execution_completed"])
        self.assertIsNone(explore["outcome"]["scoped_success"])
        self.assertNotIn("delivery_accepted", {k for k, v in explore["outcome"].items() if v})

    def test_small_skips_acceptance_and_base_gate_that_feature_and_careful_run(self):
        small = final(rec("planned_preview_and_approval"), "preview_mode_small")["obligations"]
        feature = final(rec("planned_preview_and_approval"), "preview_mode_feature")["obligations"]
        careful = final(rec("planned_preview_and_approval"), "preview_mode_careful")["obligations"]
        self.assertEqual([small["base_gate"], feature["base_gate"], careful["base_gate"]], [False, True, True])
        self.assertEqual([small["acceptance"], feature["acceptance"], careful["acceptance"]], [False, False, True])
        self.assertEqual([small["round_review"], feature["round_review"], careful["round_review"]],
                         [False, True, True])

    def test_fix_and_careful_reach_the_documented_stop_or_preview(self):
        pre = rec("planned_preview_and_approval")
        self.assertEqual(final(pre, "preview_mode_fix")["exit_code"], 11)
        self.assertIn("a fix is one ticket", final(pre, "preview_mode_fix")["reason"])
        careful = final(rec("planned_careful_blocked"), "run")
        self.assertEqual((careful["exit_code"], careful["terminal_reason"]), (12, "acceptance_inconclusive"))


class Checkpoints(unittest.TestCase):
    """One test per checkpoint, each citing the scenario step that is its evidence."""

    # 1 -------------------------------------------------------------------------------------------------------
    def test_01_intake_takes_exactly_one_input_and_records_the_starting_commit(self):
        quick = rec("direct_quick")
        run = final(quick, "run")
        self.assertTrue(run["feature"].startswith("task-"))
        self.assertRegex(run["delivery_id"], r"^[0-9a-f]{32}$")
        self.assertEqual((run["attempt"], run["base"]), (1, quick.facts["base"]))
        self.assertEqual(run["requested_route"], "auto")
        routes = rec("direct_routes")
        # argparse: exactly one of --task/--ticket/--plan/--resume, a usage error (exit 2) with no JSON
        self.assertEqual(routes.get("two_inputs")["code"], 2)
        self.assertIn("--plan: not allowed with argument --task", routes.get("two_inputs")["stderr"])
        ticket = final(routes, "ticket_intake")  # the third input kind; `--resume` is covered by checkpoint 2
        self.assertEqual((ticket["status"], ticket["selected_route"], ticket["source"]), ("preview", "small", "override"))
        self.assertEqual(routes.get("no_input")["code"], 2)
        self.assertIn("is required", routes.get("no_input")["stderr"])
        planned = rec("planned_pause_resume")
        preview = final(planned, "preview")
        self.assertEqual((preview["status"], preview["source"]), ("preview", "plan"))
        self.assertEqual(preview["approved_scope"], ["01", "02"])
        self.assertRegex(preview["reviewed_revision"], r"^[0-9a-f]{40}$")
        self.assertEqual(planned.facts["calls_after_preview"], 0)
        self.assertFalse(rec("planned_preview_and_approval").facts["state_after_preview"])

    # 2 -------------------------------------------------------------------------------------------------------
    def test_02_preflight_blocks_before_any_agent_and_recovery_restores_the_same_delivery(self):
        block = rec("direct_pause_and_block")
        blocked = final(block, "preflight_failed")
        self.assertEqual((blocked["preflight"], blocked["agent_calls"], blocked["exit_code"]), ("failed", 0, 12))
        self.assertIn("exited 7", blocked["reason"])
        self.assertEqual(json.loads(block.files["preflight_report"])["terminal_reason"], "preflight_failed")
        self.assertEqual(final(rec("direct_quick"), "run")["preflight"], "no_probe")
        missing = final(rec("direct_routes"), "resume_unknown_delivery")
        self.assertEqual((missing["status"], missing["exit_code"], missing["agent_calls"]), ("blocked", 12, 0))
        self.assertEqual(missing["operation"], "resume")
        planned = rec("planned_pause_resume")
        one, two = final(planned, "attempt1"), final(planned, "attempt2")
        self.assertEqual(one["delivery_id"], two["delivery_id"])
        self.assertEqual((one["attempt"], two["attempt"]), (1, 2))
        self.assertEqual(one["delivery_base"], two["delivery_base"])
        self.assertEqual(final(planned, "preview")["reviewed_revision"], one["delivery_base"])

    # 3 -------------------------------------------------------------------------------------------------------
    def test_03_route_auto_explicit_and_risk_escalation(self):
        routes = rec("direct_routes")
        for route in ("quick", "small", "fix", "feature", "careful", "explore"):
            got = final(routes, "preview_" + route)
            self.assertEqual((got["status"], got["selected_route"], got["agent_calls"]), ("preview", route, 0))
        sensitive = final(routes, "quick_forced_on_sensitive")
        self.assertEqual((sensitive["selected_route"], sensitive["exit_code"]), ("careful", 11))
        shared = final(routes, "quick_forced_on_shared")
        self.assertEqual((shared["selected_route"], shared["exit_code"]), ("feature", 11))
        self.assertEqual(final(routes, "no_launcher")["status"], "planning_required")
        auto = final(rec("direct_quick"), "run")
        self.assertEqual((auto["selected_route"], auto["requested_route"], auto["source"]),
                         ("quick", "auto", "assessment"))
        pre = rec("planned_preview_and_approval")
        self.assertEqual(final(pre, "preview_legacy")["selected_route"], "legacy")  # a plan with no Mode: line
        for mode in ("small", "feature", "careful"):
            got = final(pre, "preview_mode_" + mode)
            self.assertEqual((got["selected_route"], got["strategy"]), (mode, "planned"))

    # 4 -------------------------------------------------------------------------------------------------------
    def test_04_work_path_per_route(self):
        pre = rec("planned_preview_and_approval")
        got = {m: final(pre, "preview_mode_" + m) for m in ("small", "feature", "careful", "fix", "explore")}
        expected = {"small": (0, "preview"), "feature": (0, "preview"), "careful": (0, "preview"),
                    "fix": (11, "escalation_required"), "explore": (10, "clarification_required")}
        for mode, (code, status) in expected.items():
            self.assertEqual((got[mode]["exit_code"], got[mode]["status"]), (code, status), mode)
        self.assertEqual(got["fix"]["next_route"], "feature")
        self.assertIn("Choose Feature or Careful", got["explore"]["reason"])
        order = ("small", "feature", "careful")
        obligations = [got[m]["obligations"] for m in order]
        self.assertEqual([o["reviewers"] for o in obligations], [1, 2, 2])
        self.assertEqual([o["gate_every"] for o in obligations], [0, 3, 1])
        self.assertEqual([o["fast"] for o in obligations], [True, False, False])
        self.assertTrue(all(o["whole_delivery_review"] for o in obligations))
        routes = rec("direct_routes")
        self.assertEqual(final(routes, "preview_quick")["strategy"], "direct")
        self.assertEqual(final(routes, "preview_explore")["strategy"], "discovery")
        self.assertEqual(final(routes, "preview_feature")["strategy"], "planned")

    # 5 -------------------------------------------------------------------------------------------------------
    def test_05_plan_is_drafted_reviewed_independently_and_published_only_after_approval(self):
        head = rec("headless_planning")
        order = head.facts["planning_roles"]  # scouts, then the planner, then the independent plan reviewer
        self.assertEqual(order, ["scout", "web", "planner", "plan-reviewer"])
        draft = head.get("draft")
        self.assertEqual((draft["json"]["planning_scouts"], draft["json"]["driver_agent_calls"]), (2, 0))
        events = head.facts["final/events"]
        self.assertEqual(events[:5], ["PLAN-SCOUTS", "PLAN-PROMPT", "PLAN-REVIEW-PROMPT", "PLAN-ACCEPT", "MODE-FIT"])
        self.assertNotIn("ticket-builder", head.facts["final/roles"][:1])
        self.assertEqual((draft["code"], draft["json"]["status"]), (10, "approval_required"))
        self.assertFalse(head.facts["plan_dir_after_draft"])
        self.assertEqual(head.get("stale_digest")["code"], 10)
        done = head.get("approved")
        self.assertEqual((done["code"], done["json"]["status"], done["json"]["feature_accepted"]),
                         (0, "completed", True))
        self.assertEqual(done["json"]["approval_digest"], draft["json"]["approval_digest"])
        self.assertTrue(json.loads(head.files["review_receipt"]))
        # a supplied plan is validated, never redrafted: no planner or plan reviewer is launched
        self.assertFalse({"feature-planner", "plan-reviewer"} & set(rec("planned_pause_resume").facts["attempt2/roles"]))
        self.assertNotIn("PLAN-PROMPT", rec("planned_pause_resume").facts["attempt2/events"])
        # a fix plan must be one ticket (validated before approval)
        self.assertIn("a fix is one ticket", final(rec("planned_preview_and_approval"), "preview_mode_fix")["reason"])

    # 6 -------------------------------------------------------------------------------------------------------
    def test_06_approval_is_exact_and_a_changed_plan_needs_a_new_digest(self):
        pre = rec("planned_preview_and_approval")
        digest = final(pre, "preview_legacy")["approval_digest"]
        self.assertRegex(digest, r"^[0-9a-f]{64}$")
        for step in ("no_approval", "wrong_digest", "old_digest_after_change"):
            got = final(pre, step)
            self.assertEqual((got["status"], got["exit_code"], got["agent_calls"]), ("approval_required", 10, 0), step)
        changed = final(pre, "preview_changed")["approval_digest"]
        self.assertNotEqual(changed, digest)
        self.assertEqual(final(pre, "old_digest_after_change")["approval_digest"], changed)
        self.assertEqual(pre.facts["agent_calls_before_approval"], 0)
        planned = rec("planned_pause_resume")
        first = final(planned, "attempt1")
        self.assertEqual(first["approval_digest"], final(planned, "preview")["approval_digest"])
        record = json.loads(planned.files["attempt3/delivery"])
        self.assertEqual({a["approval_digest"] for a in record["attempts"]}, {first["approval_digest"]})
        self.assertEqual(record["approvals"][0]["approved_scope"], ["01", "02"])
        self.assertEqual(record["approvals"][0]["approval_digest"], first["approval_digest"])

    # 7 -------------------------------------------------------------------------------------------------------
    def test_07_verification_is_prepared_before_the_first_build_when_the_mode_asks(self):
        blocked = rec("planned_careful_blocked")
        run = final(blocked, "run")
        self.assertEqual((run["status"], run["exit_code"], run["terminal_reason"]), ("blocked", 12, "acceptance_inconclusive"))
        self.assertEqual(set(blocked.facts["run/roles"]), {"flow-tester"})
        events = blocked.facts["run/events"]
        self.assertLess(events.index("BASE-GATE-PASS"), events.index("TEST"))
        self.assertNotIn("BUILD", events)
        feature = rec("planned_feature_run").facts["run/events"]
        self.assertLess(feature.index("BASE-GATE-PASS"), feature.index("BUILD"))
        small = rec("planned_small_run").facts["run/events"]
        self.assertNotIn("BASE-GATE-PASS", small)
        self.assertNotIn("TEST", small)

    # 8 -------------------------------------------------------------------------------------------------------
    def test_08_dependent_ticket_is_scheduled_only_after_its_blocker_resolved(self):
        planned = rec("planned_pause_resume")
        status = final(planned, "status_after_1")
        self.assertEqual({t["label"]: (t["status"], t["blocked_by"], t["ready"]) for t in status["tickets"]},
                         {"01": ("resolved", [], False), "02": ("open", ["01"], True)})
        self.assertEqual((status["ready_tickets"], status["pending_tickets"]), (["02"], ["02"]))
        self.assertIn("Status: resolved", planned.facts["tickets_after_1"]["01"])
        self.assertIn("Status: open", planned.facts["tickets_after_1"]["02"])
        self.assertEqual(planned.facts["attempt1/events"].count("BUILD"), 2)  # ticket 01 and its repair, none for 02
        self.assertEqual(planned.facts["attempt2/events"].count("BUILD"), 3)
        self.assertEqual(final(planned, "attempt1")["approved_scope"], final(planned, "attempt2")["approved_scope"])
        single = rec("single_tickets_engine").facts["seen"]
        self.assertEqual([line.split()[2] for line in single if line.startswith("BUILD")], ["01", "02", "03"])

    # 9 -------------------------------------------------------------------------------------------------------
    def test_09_builder_commits_work_and_roles_run_in_order(self):
        planned = rec("planned_pause_resume")
        self.assertEqual(planned.facts["attempt1/roles"][:2], ["ticket-builder", "ticket-reviewer"])
        self.assertEqual([planned.facts[k] for k in ("builders_after_1", "builders_after_2", "builders_after_3")],
                         [2, 3, 3])
        quick = final(rec("direct_quick"), "run")
        self.assertEqual(quick["direct_agent_calls"], 2)  # the assessment scout and the builder
        self.assertEqual({m["role"] for m in quick["model_usage"]}, {"scout", "builder"})
        self.assertNotEqual(quick["head"], quick["base"])
        self.assertEqual(rec("direct_quick").facts["porcelain_after_run"], "")

    # 10 ------------------------------------------------------------------------------------------------------
    def test_10_ticket_checks_run_per_ticket_and_a_failing_check_blocks(self):
        events = rec("planned_pause_resume").facts["attempt2/events"]
        for name in ("CHECKS", "GATE-FULL", "GATE-PASS", "GUARD-PASS", "CHANGED", "DONEWHEN-SKIP"):
            self.assertIn(name, events, name)
        failing = final(rec("direct_pause_and_block"), "failing_check")
        self.assertEqual((failing["status"], failing["exit_code"], failing["gate_failures"]), ("failed", 12, 2))
        self.assertFalse(failing["outcome"]["scoped_success"])
        self.assertEqual(failing["outcome"]["verification"], "failed")
        self.assertEqual(failing["repair_attempts"], 1)
        engine = rec("stories_engine").facts["events"]
        self.assertEqual(engine.count("TICKET-VERIFIED"), 5)
        for name in ("GATE-QUICK", "GUARD-PASS", "FOOTPRINT-PASS", "GATE-FULL"):
            self.assertIn(name, engine)

    # 11 ------------------------------------------------------------------------------------------------------
    def test_11_review_rejection_sends_the_ticket_back_to_its_builder(self):
        planned = rec("planned_pause_resume")
        roles = planned.facts["attempt1/roles"]
        self.assertEqual(roles[:4], ["ticket-builder", "ticket-reviewer", "ticket-builder", "ticket-reviewer"])
        events = planned.facts["attempt1/events"]
        fail = events.index("VERDICT-FAIL")
        self.assertLess(fail, events.index("VERDICT-PASS"))
        self.assertIn("BUILD", events[fail:])
        self.assertIn("round 1", planned.facts["tickets_after_1"]["01"])
        self.assertIn("REVIEW: FAIL", planned.facts["tickets_after_1"]["01"])
        small = rec("planned_small_run").facts["run/events"]
        self.assertEqual(small.count("REVIEW-DEFERRED"), 1)
        self.assertEqual(small.count("REVIEW"), 1)  # one review of the whole feature, at the end
        story = rec("stories_engine")
        self.assertEqual(story.get("verdict_fail")["stdout"], "OK")
        self.assertIn("STORY-FAIL", story.facts["events"])

    # 12 ------------------------------------------------------------------------------------------------------
    def test_12_whole_delivery_needs_verified_and_reviewed_revision(self):
        planned = rec("planned_pause_resume")
        done = final(planned, "attempt2")
        self.assertTrue(done["feature_accepted"])
        self.assertEqual((done["evidence"]["reviewed"], done["evidence"]["verified"]), (True, True))
        self.assertEqual(sorted(done["evidence"]["tickets"]), ["01", "02"])
        self.assertEqual(done["evidence"]["review_base"], done["delivery_base"])
        self.assertEqual(done["outcome"]["revision"], done["evidence"]["revision"])
        self.assertTrue(done["outcome"]["delivery_accepted"])
        self.assertIn("FEATURE-PASS", planned.facts["attempt2/events"])
        self.assertIn("FEATURE-PASS", rec("planned_small_run").facts["run/events"])
        paused = final(planned, "attempt1")
        self.assertFalse(paused["feature_accepted"])
        self.assertFalse(paused["outcome"]["delivery_accepted"])
        self.assertNotIn("evidence", paused)

    # 13 ------------------------------------------------------------------------------------------------------
    def test_13_ticket_limit_pauses_with_exit_15_and_resume_advances_the_attempt(self):
        planned = rec("planned_pause_resume")
        first = planned.get("attempt1")
        self.assertEqual((first["code"], first["json"]["status"], first["json"]["terminal_reason"]), (15, "paused", "paused"))
        result = json.loads(planned.files["attempt1/result"])
        self.assertEqual((result["driver_exit_code"], result["exit_code"]), (15, 15))
        self.assertTrue(result["line"].startswith("HANDOFF "))
        self.assertEqual(final(planned, "attempt2")["attempt"], 2)
        stories = rec("stories_cli")
        self.assertEqual([stories.get(n)["code"] for n in ("attempt1", "attempt2")], [15, 0])
        engine = rec("stories_engine")
        self.assertEqual(engine.get("next_pause")["stdout"], "HANDOFF /feature-flow f")
        self.assertEqual(engine.get("resume_next_0")["stdout"].split()[:2], ["BUILD", "plans/f/tasks/03-t3.md"])
        # the time limit (exit 14, WAKE time) is covered at the Driver seam
        before = helpers.checkout_state()
        with tempfile.TemporaryDirectory() as outer:
            top = Path(outer).resolve()
            driver = drive.Driver("f", top, None, None, {"FLOW_TRUST": "a.b", "FLOW_SESSION": "s",
                                                         "FLOW_DRIVE_MINUTES": "5"})
            driver.deadline = 0.0
            with self.assertRaises(drive.Wake) as caught:
                driver.out_of_time()
            self.assertEqual(caught.exception.reason, "time")
            self.assertEqual(drive_result.exit_code("time"), 14)
            self.assertEqual(helpers.checkout_state(), before)

    # 14 ------------------------------------------------------------------------------------------------------
    def test_14_decision_reads_exit_status_outcome_and_revision_together(self):
        quick = final(rec("direct_quick"), "run")
        self.assertEqual((quick["exit_code"], quick["status"]), (0, "completed"))
        self.assertEqual((quick["outcome"]["revision"], quick["revision"]), (quick["head"], quick["head"]))
        self.assertEqual((quick["outcome"]["scoped_success"], quick["outcome"]["delivery_accepted"]), (True, None))
        planned = rec("planned_pause_resume")
        done = final(planned, "attempt2")
        self.assertEqual((done["exit_code"], done["status"], done["outcome"]["exit_code"]), (0, "completed", 0))
        self.assertTrue(done["outcome"]["delivery_accepted"])
        paused = final(planned, "attempt1")
        self.assertEqual((paused["exit_code"], paused["outcome"]["execution_completed"]), (15, False))
        self.assertEqual(paused["next_action"]["owner"], "runner")
        self.assertEqual(final(rec("planned_careful_blocked"), "run")["outcome"]["status"], "blocked")
        expansion = final(rec("direct_routes"), "scope_expansion")
        self.assertEqual((expansion["exit_code"], expansion["next_route"]), (11, "careful"))
        self.assertEqual(final(rec("direct_pause_and_block"), "ask_user")["next_action"]["action"],
                         "Can the contract change?")

    # 15 ------------------------------------------------------------------------------------------------------
    def test_15_decision_and_attempts_are_persisted_in_the_private_delivery_record(self):
        planned = rec("planned_pause_resume")
        record = json.loads(planned.files["attempt3/delivery"])
        self.assertEqual([(a["attempt"], a["outcome"]["status"], a["outcome"]["exit_code"]) for a in record["attempts"]],
                         [(1, "paused", 15), (2, "completed", 0), (3, "completed", 0)])
        self.assertEqual(record["latest"]["attempt"], 3)
        self.assertEqual(record["delivery_id"], final(planned, "attempt1")["delivery_id"])
        self.assertEqual(record["latest"]["outcome"], final(planned, "attempt3")["outcome"])
        first = json.loads(planned.files["attempt1/delivery"])
        self.assertEqual([a["attempt"] for a in first["attempts"]], [1])  # each attempt is appended, never rewritten
        self.assertEqual(first["attempts"][0], record["attempts"][0])
        for name in ("delivery-f.json", "flow-f.log", "result-f.json", "reports/f.json", "layout-f.json"):
            self.assertIn(name, planned.facts["state_files"])
        direct = rec("direct_quick")
        delivery = json.loads(direct.files["delivery"])
        self.assertEqual(delivery["latest"]["outcome"], final(direct, "run")["outcome"])
        self.assertEqual(delivery["direct_binding"]["scope"], ["ui/button label"])
        self.assertTrue(any(n.startswith("delivery-task-") for n in direct.facts["state_files"]))
        self.assertTrue(any(n.startswith("routing-task-") for n in direct.facts["state_files"]))
        self.assertEqual(json.loads(direct.files["report"])["requested_route"], "auto")
        # an approval stop is persisted too: a delivery id and attempt exist before any work
        stop = final(rec("planned_preview_and_approval"), "no_approval")
        self.assertEqual((stop["attempt"], stop["outcome"]["status"]), (1, "approval_required"))

    # 16 ------------------------------------------------------------------------------------------------------
    def test_16_exports_retro_json_and_both_status_json_formats(self):
        planned = rec("planned_pause_resume")
        for attempt, number in (("attempt1", 1), ("attempt2", 2)):
            outcome = json.loads(planned.files[attempt + "/export/outcome.json"])
            self.assertEqual((outcome["delivery_id"], outcome["attempt"]),
                             (final(planned, attempt)["delivery_id"], number))
            self.assertEqual(outcome["outcome"], final(planned, attempt)["outcome"])
            self.assertEqual(planned.facts[attempt + "/export_files"],
                             ["outcome.json", "report.txt", "retro.json", "retro.md", "status.json"])
            self.assertEqual(json.loads(planned.files[attempt + "/export/retro.json"])["attempt"], number)
        self.assertIn("| Status | paused |", planned.files["attempt1/export/retro.md"])
        retro = final(planned, "retro_after_2")
        self.assertEqual(planned.get("retro_after_2")["code"], 0)
        self.assertEqual((retro["status"], retro["attempt"], len(retro["attempts"])), ("completed", 2, 2))
        self.assertTrue(retro["feature_accepted"])
        # status format 1, the graph: `feature-flow status f --json`
        graph = final(planned, "status_after_2")
        self.assertEqual((graph["counts"]["resolved"], graph["counts"]["total"]), (2, 2))
        self.assertEqual((graph["delivery_id"], graph["outstanding"]), (retro["delivery_id"], []))
        self.assertEqual(json.loads(planned.files["attempt2/export/status.json"])["counts"], graph["counts"])
        # status format 2, the run/delivery JSON: stdout of `run`, outcome.json and retro.json agree on the outcome
        self.assertEqual(retro["outcome"], final(planned, "attempt2")["outcome"])
        # a direct delivery has no ticket graph: graph status refuses (exit 2); retro and exports stand in
        direct = rec("direct_quick")
        self.assertEqual(direct.get("status_graph")["code"], 2)
        self.assertIn("cannot read the current ticket inventory", direct.get("status_graph")["stderr"])
        self.assertEqual(direct.get("retro_json")["code"], 0)
        self.assertEqual(sorted(k for k in direct.files if k.startswith("export/")),
                         ["export/outcome.json", "export/retro.json", "export/retro.md"])
        self.assertIn("### Feature Flow retrospective", direct.get("retro_markdown")["stdout"])
        # --strict exits 2 once the checkout moved on, and still prints the current picture
        for record, step in ((planned, "retro_strict_stale"), (direct, "retro_strict_stale")):
            stale = record.get(step)
            self.assertEqual((stale["code"], stale["json"]["status"]), (2, "stale"))
            self.assertIn("stale or incomplete", stale["stderr"])
            self.assertIsNone(stale["json"]["feature_accepted"])

    # 17 ------------------------------------------------------------------------------------------------------
    def test_17_receipt_verifies_and_rejects_stale_wrong_or_superseded(self):
        planned = rec("planned_pause_resume")
        ok = planned.get("publish_attempt2")
        self.assertEqual((ok["code"], ok["json"]["verified"], ok["json"]["attempt"], ok["json"]["strategy"]),
                         (0, True, 2, "planned"))
        reasons = {"publish_attempt1_paused_producer": "consistent evidence",
                   "publish_attempt2_with_attempt1_stdout": "producer stdout differs",
                   "publish_wrong_approval": "approved scope or policy differs",
                   "publish_missing_ticket": "approved scope or policy differs",
                   "publish_superseded_attempt2": "consistent evidence",
                   "publish_stale_attempt3": "consistent evidence"}
        for step, text in reasons.items():
            got = planned.get(step)
            self.assertEqual((got["code"], got["stdout"]), (12, ""), step)
            self.assertIn(text, got["stderr"], step)
        self.assertEqual(planned.get("publish_attempt3")["json"]["attempt"], 3)
        quick = rec("direct_quick")
        self.assertEqual((quick.get("publish_ok")["json"]["strategy"], quick.get("publish_with_producer")["code"]),
                         ("direct", 0))
        for step in ("publish_wrong_file", "publish_wrong_attempt", "publish_wrong_baseline",
                     "publish_stale_revision", "publish_new_revision", "publish_producer_exit_nonzero"):
            self.assertEqual(quick.get(step)["code"], 12, step)
        small = rec("planned_small_run")
        self.assertEqual((small.get("publish_ok")["code"], small.get("publish_with_producer")["code"]), (0, 0))
        for step in ("publish_wrong_approval", "publish_missing_ticket", "publish_stale"):
            self.assertEqual(small.get(step)["code"], 12, step)
        for record in (planned, quick, small):  # verify-only: nothing in these runs used --draft or the network
            self.assertFalse([s for s in record.steps if "--draft" in s["argv"]])


class EngineSeam(unittest.TestCase):
    """Whole sessions of Fix, Explore, Small, Feature and Careful through scripts/flow.py (the golden-flow
    scenarios, run to DONE). The fake CLI launcher cannot play a test-first builder or a tester, so these modes'
    later checkpoints are evidenced here, at the engine, by the conductor log."""

    def events(self, mode):
        record = rec("engine_" + mode)
        self.assertTrue(record.facts["last_answer"].startswith("DONE "), record.facts["last_answer"])
        self.assertEqual(record.facts["events"].count("DONE"), 1)
        return record.facts["events"]

    def test_fix_one_ticket_one_reviewer_full_gate_each_ticket(self):
        events = self.events("fix")
        self.assertEqual(events[:4], ["MODE-FIX", "START", "DRIVER-PERSON", "PROFILE-NORMAL"])
        for name in ("BUILD", "GATE-FULL", "GUARD-PASS", "DONEWHEN-PASS", "REVIEW-SINGLE", "VERDICT-PASS"):
            self.assertIn(name, events, name)
        self.assertNotIn("BASE-GATE-PASS", events)  # cp7: a fix needs no base gate; its plan must be test-first
        self.assertEqual(events.count("BUILD"), 1)
        self.assertEqual(events.count("REVIEW"), 1)
        self.assertEqual(rec("engine_fix").facts["calls"].count("next"), 3)

    def test_fix_plan_must_be_one_test_first_ticket(self):
        pre = rec("planned_preview_and_approval")
        self.assertEqual(pre.get("preview_mode_fix")["code"], 11)  # two tickets
        blocked = final(pre, "preview_fix_not_test_first")
        self.assertEqual(blocked["exit_code"], 12)
        self.assertIn("test-first", blocked["reason"])
        self.assertNotIn("approval_digest", blocked)
        ready = final(pre, "preview_fix_test_first")
        self.assertEqual((ready["status"], ready["selected_route"], ready["approved_scope"]), ("preview", "fix", ["01"]))
        self.assertTrue(ready["approval_digest"])  # a Type: fix, Test first: yes ticket with a check block is approvable

    def test_explore_is_built_as_feature_after_discovery(self):
        events = self.events("explore")
        self.assertEqual(events[0], "MODE-EXPLORE")
        self.assertIn("PROFILE-STANDARD", events)  # standard profile, i.e. Feature
        self.assertLess(events.index("BASE-GATE-PASS"), events.index("BUILD"))
        for name in ("REVIEW-DEFERRED", "CHECKPOINT-PASS", "FEATURE-PASS"):
            self.assertIn(name, events, name)

    def test_small_defers_ticket_reviews_to_one_review_of_the_whole_feature(self):
        events = self.events("small")
        self.assertEqual(events[:2], ["MODE-SMALL", "GATE-END"])
        self.assertIn("PROFILE-FAST", events)
        self.assertNotIn("BASE-GATE-PASS", events)
        self.assertEqual(events.count("REVIEW-DEFERRED"), 2)
        self.assertEqual(events.count("REVIEW"), 1)
        self.assertLess(events.index("CHECKPOINT"), events.index("REVIEW"))
        self.assertLess(events.index("REVIEW"), events.index("FEATURE-PASS"))

    def test_feature_writes_acceptance_tests_first_and_a_failed_review_becomes_a_fix_ticket(self):
        events = self.events("feature")
        self.assertLess(events.index("BASE-GATE-PASS"), events.index("TEST"))
        self.assertLess(events.index("TEST-WRITTEN"), events.index("BUILD"))  # cp7 before cp9
        self.assertEqual(events.count("BUILD"), 3)  # two tickets and the review-fix ticket
        fail = events.index("FEATURE-FAIL")
        self.assertLess(events.index("VERDICT-FAIL"), fail)
        self.assertIn("BUILD", events[fail:])
        self.assertEqual(events.count("ACCEPT-PASS"), 3)
        self.assertIn("FEATURE-PASS", events)
        self.assertIn("03-feature-review-fixes-1.md", rec("engine_feature").files["transcript"])

    def test_careful_leases_two_lanes_and_merges_each_after_the_full_gate(self):
        events = self.events("careful")
        self.assertEqual(events[:4], ["MODE-CAREFUL", "START", "DRIVER-PERSON", "PROFILE-CAREFUL"])
        self.assertLess(events.index("BASE-GATE-PASS"), events.index("LEASE-1"))
        self.assertEqual((events.count("LEASE-1"), events.count("LEASE-2")), (1, 1))
        self.assertEqual(events.count("GATE-FULL"), 3)  # the full gate on each ticket and once more at the end
        self.assertEqual(events.count("FOOTPRINT-PASS"), 2)
        self.assertEqual(events.count("MERGE-GATE-FULL-PASS"), 2)
        self.assertEqual(sorted(e for e in events if e.startswith("MERGED-")), ["MERGED-1", "MERGED-2"])
        self.assertIn("WAIT", events)
        self.assertEqual(events.count("VERDICT-PASS"), 3)  # two ticket reviews and the whole-round review
        self.assertIn("FEATURE-PASS", events)


class QuickVersusQuick(unittest.TestCase):
    """Quick as a ROUTE (no plan, direct edit) versus a `Quick:` CHECK line (a fast gate inside a planned run)."""

    def test_quick_route_needs_no_quick_line_and_checks_test_and_lint(self):
        run = final(rec("direct_quick"), "run")
        self.assertEqual((run["selected_route"], run["strategy"]), ("quick", "direct"))
        self.assertEqual(run["verification"]["checks"], ["Test", "Lint"])

    def test_a_quick_line_in_a_direct_run_replaces_test_as_the_check_but_not_the_route(self):
        line = rec("direct_quick_command_line")
        self.assertIn("Quick:", line.facts["commands"])
        run = final(line, "run")
        self.assertEqual((run["selected_route"], run["strategy"], run["exit_code"]), ("quick", "direct", 0))
        self.assertEqual(run["verification"]["checks"], ["Quick", "Lint"])

    def test_quick_routing_is_refused_by_risk_not_by_commands(self):
        routes = rec("direct_routes")
        self.assertEqual(final(routes, "quick_forced_on_sensitive")["selected_route"], "careful")
        self.assertEqual(final(routes, "quick_forced_on_shared")["selected_route"], "feature")

    def test_in_a_planned_run_the_quick_line_is_the_gate_between_tickets_and_never_the_route(self):
        stories = rec("stories_cli")
        self.assertEqual(final(stories, "attempt1")["selected_route"], "legacy")
        self.assertEqual(final(stories, "attempt1")["strategy"], "planned")
        events = stories.facts["attempt2/events"]
        self.assertIn("GATE-QUICK", events)
        self.assertIn("GATE-FULL", events)
        engine = rec("single_tickets_engine").facts["events"]
        self.assertEqual((engine.count("GATE-QUICK"), engine.count("GATE-FULL")), (2, 1))  # last ticket runs the full Test
        first_full = engine.index("GATE-FULL")
        self.assertEqual(engine[:first_full].count("GATE-QUICK"), 2)


class ExitCodes(unittest.TestCase):
    def all_run_steps(self):
        for name in lab.SCENARIOS:
            if name in ("headless_planning", "stories_cli", "planned_feature_run"):
                continue
            for step in rec(name).steps:
                if step["argv"][:1] == ["run"] and isinstance(step["json"], dict) and "exit_code" in step["json"]:
                    yield name, step

    def test_the_json_exit_code_is_the_process_exit_code(self):
        seen = set()
        for name, step in self.all_run_steps():
            self.assertEqual(step["json"]["exit_code"], step["code"], "%s/%s" % (name, step["name"]))
            seen.add(step["code"])
        self.assertTrue({0, 10, 11, 12, 15} <= seen, seen)

    def test_each_code_has_a_scenario_that_produces_it(self):
        expected = {
            0: [("direct_quick", "run", "completed"), ("planned_pause_resume", "attempt2", "completed"),
                ("planned_preview_and_approval", "preview_legacy", "preview")],
            10: [("planned_preview_and_approval", "no_approval", "approval_required"),
                 ("direct_routes", "explore_run", "clarification_required"),
                 ("direct_pause_and_block", "ask_user", "clarification_required")],
            11: [("direct_routes", "scope_expansion", "escalation_required"),
                 ("direct_routes", "quick_forced_on_sensitive", "escalation_required")],
            12: [("planned_careful_blocked", "run", "blocked"), ("direct_pause_and_block", "failing_check", "failed"),
                 ("direct_pause_and_block", "preflight_failed", "blocked"),
                 ("direct_routes", "no_launcher", "planning_required")],
            15: [("planned_pause_resume", "attempt1", "paused")],
        }
        for code, cases in expected.items():
            for name, step, status in cases:
                got = rec(name).get(step)
                self.assertEqual((got["code"], got["json"]["status"]), (code, status), "%s/%s" % (name, step))
        self.assertEqual(rec("direct_routes").get("two_inputs")["code"], 2)  # usage error, no JSON

    def test_publish_exits_12_for_every_rejection_and_0_for_a_verified_receipt(self):
        for name in ("direct_quick", "planned_pause_resume", "planned_small_run"):
            for step in rec(name).steps:
                if step["argv"][:1] == ["publish"]:
                    self.assertIn(step["code"], (0, 12), "%s/%s" % (name, step["name"]))
                    self.assertEqual(bool(step["json"]), step["code"] == 0)

    def test_the_documented_exit_code_table_is_the_drivers(self):
        # docs/ci.md "Exit codes": the drive result codes behind `run`; 17 is "other", 18 is waiting
        self.assertEqual(drive_result.EXIT_CODES, {"done": 0, "ask-user": 10, "replan": 11, "stop": 12, "limit": 13,
                                                   "time": 14, "handoff": 15, "launcher": 16, "waiting": 18})
        self.assertEqual(drive_result.OTHER, 17)
        self.assertEqual(drive_result.exit_code("spawn"), 17)
        doc = (helpers.ROOT / "docs" / "ci.md").read_text(encoding="utf-8")
        for code in (0, 10, 11, 12, 13, 14, 15, 16, 17, 18):
            self.assertRegex(doc, r"(?m)^\| (\d+, )?%s(, \d+)? \|" % code)


class Stories(unittest.TestCase):
    """Two stories with a dependent ticket each, a fresh builder, a rejected story review, bounded repair, a pause
    and a resume. The story is owned on one lane and only the engine resolves tickets."""

    def test_each_story_is_claimed_once_in_order_and_owned_on_one_lane(self):
        engine = rec("stories_engine")
        log = engine.facts["log"]
        self.assertEqual(engine.facts["events"].count("STORY-CLAIM"), 2)
        self.assertIn("STORY-BUILD s1 2", log)
        self.assertIn("STORY-BUILD s2 2", log)
        builds = [line.split()[2] for line in
                  (engine.get(n)["stdout"] for n in [s["name"] for s in engine.steps]) if line.startswith("BUILD")]
        self.assertEqual(builds, ["01", "02", "02", "02", "03", "04"])  # B only after A; 02 again for takeover and repair
        rows = log_rows(log)
        claims = [i for i, r in enumerate(rows) if r[1] == "TICKET-CLAIM" and r[0] == "02"]
        verified_one = next(i for i, r in enumerate(rows) if r[1] == "TICKET-VERIFIED" and r[0] == "01")
        self.assertLess(verified_one, claims[0])  # ticket 02 is leased only after 01 was verified
        self.assertEqual(engine.facts["state_before_resume"]["done"], "3")
        self.assertEqual(engine.facts["story_lane_while_s1_claimed"], {"story_lane.s1": "0"})  # owned on lane 0
        self.assertEqual(engine.facts["story_lane_while_s2_claimed"].get("story_lane.s2"), "0")
        for row in rows:
            if row[1] in ("STORY-CLAIM", "TICKET-CLAIM"):
                self.assertEqual(row[2].split()[1], "0", row)  # the claim names the story's single lane

    def test_a_fresh_builder_takes_over_with_the_handoff_note(self):
        engine = rec("stories_engine")
        self.assertIn("TICKET-INTERRUPTED", engine.facts["events"])
        self.assertIn("ATTEMPT-NOTE", engine.facts["events"])
        self.assertEqual(engine.get("next_ticket_2")["stdout"].split()[:2], engine.get("next_ticket_2_second_builder")["stdout"].split()[:2])
        self.assertIn("A is done; B reads it", engine.get("prompt_ticket_2")["stdout"])

    def test_a_review_rejection_reopens_only_the_failing_ticket_and_repair_is_bounded(self):
        engine = rec("stories_engine")
        rows = log_rows(engine.facts["log"])
        verified = [r[0] for r in rows if r[1] == "TICKET-VERIFIED"]
        self.assertEqual(sorted(verified), ["01", "02", "02", "03", "04"])  # 02 twice: once per build, around STORY-FAIL
        names = [r[1] for r in rows]
        fail = names.index("STORY-FAIL")
        self.assertEqual([r[0] for r in rows[:fail] if r[1] == "TICKET-VERIFIED"].count("01"), 1)
        self.assertEqual([r[0] for r in rows[fail:] if r[1] == "TICKET-VERIFIED"].count("01"), 0)
        self.assertIn("Status: claimed", engine.facts["ticket_02_after_reject"])
        self.assertIn("not good enough", engine.facts["ticket_02_after_reject"])
        self.assertEqual(names.count("STORY-ROUND"), 1)
        self.assertEqual(names.count("VERDICT-FAIL"), 1)
        self.assertEqual(names.count("STORY-DONE"), 2)

    def test_the_session_limit_pauses_and_a_new_session_resumes_at_the_next_ticket(self):
        engine = rec("stories_engine")
        self.assertEqual(engine.get("next_pause")["stdout"], engine.get("next_pause_again")["stdout"])
        self.assertTrue(engine.get("next_pause")["stdout"].startswith("HANDOFF "))
        self.assertEqual(engine.get("start_new_session")["code"], 0)
        self.assertEqual(engine.get("resume_next_0")["stdout"].split()[2], "03")
        self.assertEqual(engine.facts["tickets"][4].count("Status: resolved"), 1)
        self.assertEqual(engine.facts["porcelain"], "")

    def test_completion_never_resolves_or_builds_again_and_a_repeated_done_is_pinned(self):
        # FINDING (pinned, current behavior): DONE is not logged exactly once. A repeated `next` after completion
        # (engine) and a no-op `--resume` of a completed delivery (CLI, attempt 3) both re-log `DONE <same sha>`.
        # Nothing is rebuilt, re-verified or resolved again; only the log line repeats.
        engine = rec("stories_engine")
        self.assertEqual(engine.facts["at_completion"]["done"], 1)  # exactly one DONE until the extra `next`
        rows = log_rows(engine.facts["log"])
        done = [i for i, r in enumerate(rows) if r[1] == "DONE"]
        self.assertEqual(len(done), 2)
        self.assertEqual(rows[done[0]][2], rows[done[1]][2])  # the same revision
        self.assertEqual([r[1] for r in rows[done[0] + 1:]], ["DONE"])  # nothing between or after but the repeat
        self.assertEqual(engine.get("next_after_done")["stdout"], engine.get("resume_next_3")["stdout"])
        verified = [(i, r[0]) for i, r in enumerate(rows) if r[1] == "TICKET-VERIFIED"]
        self.assertEqual(len(verified), engine.facts["at_completion"]["verified"])
        for ticket in ("01", "03", "04"):
            self.assertEqual([n for _, n in verified].count(ticket), 1, ticket)
        # ticket 02 is verified twice, once on each side of the story-review rejection that reopened it
        fail = [i for i, r in enumerate(rows) if r[1] == "STORY-FAIL"]
        self.assertEqual(len(fail), 1)
        second = [i for i, n in verified if n == "02"]
        self.assertEqual(len(second), 2)
        self.assertLess(second[0], fail[0])
        self.assertGreater(second[1], fail[0])
        for number in (1, 2, 3, 4):
            self.assertEqual(engine.facts["tickets"][number].count("Status: resolved"), 1)
        # the CLI path: attempt 2 completes (one DONE), attempt 3 re-checks, starts no builder, logs DONE again
        planned = rec("planned_pause_resume")
        two, three = planned.facts["attempt2/done_lines"], planned.facts["attempt3/done_lines"]
        self.assertEqual(len(two), 1)
        self.assertEqual(three, two + two)
        self.assertEqual(planned.facts["attempt3/events"].count("BUILD"), planned.facts["attempt2/events"].count("BUILD"))
        self.assertEqual(planned.facts["builders_after_3"], planned.facts["builders_after_2"])
        self.assertEqual(final(planned, "attempt3")["agent_calls"], 0)

    def test_only_the_engine_resolves_a_story_ticket(self):
        refused = rec("story_builder_cannot_resolve")
        step = refused.get("next_after_self_resolve")
        self.assertEqual(step["code"], 1)
        self.assertIn("Only the conductor resolves story tickets", step["stdout"])
        self.assertNotIn("TICKET-VERIFIED", refused.facts["events"])
        self.assertIn("Status: submitted", refused.get("prompt")["stdout"])
        self.assertNotIn("Status: resolved", refused.get("prompt")["stdout"])
        engine = rec("stories_engine")
        self.assertEqual(engine.facts["tickets"][1].count("Status: resolved"), 1)

    def test_through_the_cli_two_stories_pause_resume_and_finish_with_one_rebuild(self):
        stories = rec("stories_cli")
        self.assertEqual([stories.get(n)["code"] for n in ("attempt1", "attempt2")], [15, 0])
        first, second = final(stories, "attempt1"), final(stories, "attempt2")
        self.assertEqual((first["delivery_id"], second["delivery_id"]), (first["delivery_id"], first["delivery_id"]))
        self.assertEqual((first["attempt"], second["attempt"]), (1, 2))
        self.assertEqual(first["approved_scope"], ["01", "02", "03", "04"])
        self.assertTrue(second["feature_accepted"])
        self.assertIn("Status: resolved", stories.facts["tickets_after_1"][1])
        self.assertIn("Status: open", stories.facts["tickets_after_1"][4])
        self.assertTrue(all("Status: resolved" in text for text in stories.facts["tickets_final"].values()))
        roles = stories.facts["attempt2/roles"]
        self.assertEqual(roles.count("ticket-builder"), 5)  # four tickets and one repair after the story review
        events = stories.facts["attempt2/events"]
        self.assertEqual(events.count("STORY-CLAIM"), 2)  # each story is claimed once, across both attempts
        self.assertEqual(events.count("STORY-FAIL"), 1)
        self.assertEqual(events.count("DONE"), 1)
        self.assertEqual(stories.facts["attempt2/done_lines"][0], stories.facts["attempt2/done_lines"][-1])
        graph = final(stories, "status_final")
        self.assertEqual((graph["counts"]["resolved"], graph["outstanding"]), (4, []))

    def test_no_stale_or_superseded_receipt_is_accepted_for_the_story_delivery(self):
        stories = rec("stories_cli")
        self.assertEqual((stories.get("publish_final")["code"], stories.get("publish_final")["json"]["verified"]),
                         (0, True))
        self.assertEqual(stories.get("publish_missing_ticket")["code"], 12)
        self.assertEqual(stories.get("publish_paused_attempt1")["code"], 12)

    def test_single_tickets_without_stories_run_one_at_a_time_with_no_story_events(self):
        single = rec("single_tickets_engine")
        self.assertFalse([e for e in single.facts["events"] if e.startswith("STORY")])
        self.assertEqual(single.facts["events"].count("BUILD"), 3)
        self.assertEqual(single.facts["events"].count("VERDICT-PASS"), 3)  # each ticket has its own review
        self.assertEqual(single.facts["events"].count("DONE"), 1)
        self.assertTrue(single.facts["seen"][-1].startswith("DONE"))
        small = rec("planned_small_run")  # one planned ticket, no story
        self.assertEqual(final(small, "run")["approved_scope"], ["01"])
        self.assertFalse([e for e in small.facts["run/events"] if e.startswith("STORY")])


if __name__ == "__main__":
    unittest.main()
