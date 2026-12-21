"""A planless CI job prepares and independently reviews a draft before seeking authorization."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from test_drive import Fixture, FAKE

PREPARE = r'''
import sys
from pathlib import Path
if sys.argv[1] in ("flow-scout", "flow-web") and not Path("plans/f").is_dir():
    print("Mapped existing widget checks for " + sys.argv[1])
    sys.exit()
if sys.argv[1] == "feature-planner":
    root = Path(".feature-flow/state/draft/f")
    (root / "spec.md").write_text("# Spec\nMode: feature\n")
    (root / "map.md").write_text("# Map: f\n")
    (root / "learnings.md").write_text("# Learnings: f\n")
    (root / "tasks/01-a.md").write_text("# A\n\nType: task\nStatus: open\nBlocked by: -\n"
        "Test first: no\nCheck: none a fixture\n\nbody\n\n## Done when\n\n- x\n\n## Answer\n")
    print("PLAN: READY")
    sys.exit()
if sys.argv[1] == "plan-reviewer":
    print("PLAN-REVIEW: PASS")
    sys.exit()
'''


class HeadlessPlanning(unittest.TestCase):
    def setUp(self):
        self.fx = Fixture(self)
        repo = self.fx.repo
        shutil.rmtree(repo.path("plans/f"))
        repo.path(".feature-flow/commands.md").write_text(
            f'Test: "{sys.executable}" t.py\n')
        self.fx.script.write_text(PREPARE + FAKE)
        repo.commit("project without feature plans")

    def request(self, expected, *extra, route="feature"):
        env = self.fx.env()
        env.pop("FLOW_INVOKE", None)
        done = subprocess.run([sys.executable, "-B", "-m", "feature_flow", "run", "--task", "Build a widget",
                               "--feature", "f", "--launcher", self.fx.fake(), "--route", route,
                               "--non-interactive", *extra], env=env, cwd=self.fx.repo.dir,
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=180)
        self.assertEqual(done.returncode, expected, done.stdout + done.stderr)
        return json.loads(done.stdout)

    def check_early_retro(self, result):
        folder = self.fx.repo.path(result["reports"])
        retro = json.loads((folder / "retro.json").read_text(encoding="utf-8"))
        for key in ("delivery_id", "attempt", "outcome"):
            self.assertEqual(retro[key], result[key])
        self.assertEqual(retro["revision"], result["outcome"]["revision"])
        self.assertNotIn("PRIVATE", json.dumps(retro))

    def test_draft_approval_and_drive(self):
        first = self.request(10)
        self.check_early_retro(first)
        repo = self.fx.repo
        receipt = repo.path(".feature-flow/state/reviewed-f.json")
        path = repo.path(".feature-flow/state/plan-review-f.txt")
        path.write_text(
            'ENGINEERING: {"action":"block","summary":"Stale review","reason":"Old draft",'
            '"evidence":"Different context"}\nSTATUS: blocked\nEVIDENCE: See decision\n')
        earlier = receipt.stat().st_mtime_ns - 2_000_000_000
        os.utime(path, ns=(earlier, earlier))
        self.assertEqual(first["status"], "approval_required")
        self.assertFalse(self.fx.repo.path("plans/f").exists())
        self.assertEqual(self.request(10, "--approve", "old")["status"], "approval_required")
        final = self.request(0, "--approve", first["approval_digest"])
        self.assertEqual(final["status"], "completed")
        self.assertTrue(final["feature_accepted"])
        self.assertFalse(self.fx.repo.path("plans/f/commands.md").exists())
        report = json.loads(self.fx.repo.path(".feature-flow/state/reports/f.json").read_text())
        self.assertEqual([item["status"] for item in report["attempts"]],
                         ["approval_required", "approval_required", "completed"])
        self.assertEqual(first["planning_scouts"], 2)
        self.assertEqual(report["direct_agent_calls_total"], 4)
        self.assertEqual(final["driver_agent_calls"], len(self.fx.calls()))
        self.assertEqual(report["driver_agent_calls_total"], final["driver_agent_calls"])
        self.assertEqual(report["run_agent_calls_total"], 4 + len(self.fx.calls()))
        self.assertEqual(report["requested_route"], "feature")

    def test_later_saved_skill_review_can_stop_acceptance_of_the_same_draft(self):
        self.request(10)
        repo = self.fx.repo
        receipt = repo.path(".feature-flow/state/reviewed-f.json")
        path = repo.path(".feature-flow/state/plan-review-f.txt")
        path.write_text("Found a missing check.\nPLAN-REVIEW: FAIL\n", encoding="utf-8")
        later = receipt.stat().st_mtime_ns + 2_000_000_000
        os.utime(path, ns=(later, later))
        rc, out = repo.flow("plan-accept")
        self.assertEqual(rc, 1, out)
        self.assertIn("saved plan review did not pass", out)
        self.assertFalse(repo.path("plans/f").exists())

    def test_pending_user_consultation_survives_planless_retry_with_explicit_route(self):
        with tempfile.TemporaryDirectory() as directory:
            facts = Path(directory) / "assessment.json"
            facts.write_text(json.dumps(dict(route="feature", risk="low", consult="user",
                                             question="Which result should the widget return?")))
            first = self.request(10, "--assessment", str(facts), route="auto")
        self.assertEqual(first["status"], "clarification_required")
        retry = self.request(10)
        self.assertEqual(retry["status"], "clarification_required")
        self.assertIn("Which result should the widget return?", retry["reason"])
        self.assertEqual(retry["consultations"], ["user"])
        self.assertEqual(retry["agent_calls"], 0)
        self.assertFalse(self.fx.repo.path(".feature-flow/state/draft/f").exists())

    def test_updated_assessment_blocks_approval_and_persists_across_retries(self):
        with self.fx.repo.path(".feature-flow/commands.md").open("a") as out:
            out.write(f'Acceptance: "{sys.executable}" t.py\nAcceptance criteria: widget\n')
        self.fx.repo.commit("configure Careful acceptance")
        first = self.request(10)
        old_approval = ("--approve", first["approval_digest"])
        with tempfile.TemporaryDirectory() as directory:
            facts = Path(directory) / "assessment.json"
            for invalid in (dict(route="careful", scope=["../outside"]),
                            dict(route="feature", consult="unknown", question="Which scope?")):
                facts.write_text(json.dumps(invalid))
                self.assertEqual(self.request(12, *old_approval, "--assessment", str(facts))["status"], "blocked")
            facts.write_text(json.dumps(dict(route="feature", consult="user", question="Which scope?")))
            pause = self.request(10, *old_approval, "--assessment", str(facts))
            self.assertEqual((pause["status"], pause["reason"]), ("clarification_required", "Which scope?"))
            facts.write_text(json.dumps(dict(route="careful", risk="high")))
            updated = self.request(11, *old_approval, "--assessment", str(facts))
            self.assertEqual((updated["status"], updated["next_route"]), ("escalation_required", "careful"))
            facts.write_text(json.dumps(dict(route="quick", risk="low")))
            self.assertEqual(self.request(11, *old_approval, "--assessment", str(facts))["next_route"], "careful")
        self.assertEqual(self.request(11, *old_approval)["next_route"], "careful")
        self.assertFalse(self.fx.repo.path("plans/f").exists())
        revised = self.fx.repo.path(".feature-flow/state/draft/f/spec.md")
        revised.write_text("# Spec\nMode: careful\n")
        stale = self.request(12, *old_approval, route="auto")
        self.assertEqual(stale["status"], "planning_required")
        fresh = self.request(10, route="auto")
        self.assertEqual(fresh["selected_route"], "careful")
        self.assertNotEqual(fresh["approval_digest"], first["approval_digest"])

    def test_conductor_cannot_publish_a_draft_pending_risk_escalation(self):
        with self.fx.repo.path(".feature-flow/commands.md").open("a") as out:
            out.write(f'Acceptance: "{sys.executable}" t.py\nAcceptance criteria: widget\n')
        self.fx.repo.commit("configure Careful acceptance")
        first = self.request(10)
        with tempfile.TemporaryDirectory() as directory:
            facts = Path(directory) / "assessment.json"
            facts.write_text(json.dumps(dict(route="careful", risk="high")))
            self.request(11, "--approve", first["approval_digest"], "--assessment", str(facts))
        repo = self.fx.repo
        rc, out = repo.flow("plan-accept")
        self.assertEqual(rc, 1, out)
        self.assertIn("required careful route", out)
        self.assertFalse(repo.path("plans/f").exists())
        repo.path(".feature-flow/state/draft/f/spec.md").write_text("# Spec\nMode: careful\n")
        rc, out = repo.flow("plan-accept")
        self.assertEqual(rc, 1, out)
        self.assertIn("exact draft must pass independent review", out)
        self.assertEqual(self.request(10, route="auto")["selected_route"], "careful")

    def test_new_scope_cannot_be_ignored_when_approving_a_draft(self):
        first = self.request(10)
        approval = ("--approve", first["approval_digest"])
        path = ".github/workflows/check.yml"
        updated = self.request(11, *approval, "--scope", path)
        self.assertEqual((updated["next_route"], updated["scope"]), ("careful", [path]))
        self.assertEqual(self.request(11, *approval)["next_route"], "careful")
        self.assertFalse(self.fx.repo.path("plans/f").exists())
        self.fx.repo.path(".feature-flow/state/routing-f.json").unlink()
        missing = self.request(12, *approval)
        self.assertIn("routing checkpoint", missing["reason"])
        self.assertEqual(missing["agent_calls"], 0)
        self.assertFalse(self.fx.repo.path("plans/f").exists())

    def test_mode_fit_escalation_can_obtain_a_fresh_review(self):
        self.fx.script.write_text(PREPARE.replace("Mode: feature", "Mode: small").replace(
            'Test first: no\\nCheck:', 'Test first: no\\nLevel: 3\\nCheck:') + FAKE)
        initial = self.request(11, route="small")
        self.assertEqual(initial["next_route"], "feature")
        repo = self.fx.repo
        rc, out = repo.flow("plan-accept")
        self.assertEqual(rc, 1, out)
        self.assertIn("required feature route", out)
        repo.path(".feature-flow/state/draft/f/spec.md").write_text("# Spec\nMode: feature\n")
        with tempfile.TemporaryDirectory() as directory:
            facts = Path(directory) / "assessment.json"
            facts.write_text(json.dumps(dict(route="feature", risk="normal")))
            reviewed = self.request(10, "--assessment", str(facts), route="auto")
        self.assertEqual(reviewed["selected_route"], "feature")
        self.assertEqual(reviewed["agent_calls"], 1)
        self.assertTrue(reviewed["approval_digest"])

    def test_failed_review_cannot_be_skipped_on_retry(self):
        self.fx.script.write_text(PREPARE.replace("PLAN-REVIEW: PASS", r"Missing constraint PRIVATE\nPLAN-REVIEW: FAIL") + FAKE)
        first = self.request(12)
        self.assertEqual(first["status"], "planning_required")
        self.assertEqual(first["terminal_reason"], "plan_review_failed")
        self.check_early_retro(first)
        findings = self.fx.repo.path(first["review_findings"])
        self.assertIn("Missing constraint PRIVATE", json.loads(findings.read_text())["reply"])
        if os.name != "nt":
            self.assertEqual(findings.stat().st_mode & 0o077, 0)
        self.assertEqual(self.request(12)["status"], "planning_required")
        report = self.fx.repo.path(".feature-flow/state/reports/f.json").read_text()
        self.assertNotIn("PRIVATE", report)
        public = json.loads(report)
        self.assertEqual(public["terminal_reason"], "plan_review_failed")
        self.assertEqual(len(public["attempts"]), 2)

    def test_planner_consults_architect_then_requests_approval(self):
        ask = r'''
import sys
if sys.argv[1] == "feature-planner" and "ANSWER: GIVEN" not in sys.stdin.read():
    print("architect: Which existing entry should I use?\nPLAN: QUESTIONS")
    sys.exit()
if sys.argv[1] == "flow-architect":
    print("Use the project entry point.\nANSWER: GIVEN")
    sys.exit()
'''
        self.fx.script.write_text(ask + PREPARE + FAKE)
        first = self.request(10)
        self.assertEqual(first["consultations"], ["architect"])
        self.assertEqual(first["status"], "approval_required")
        self.fx.repo.path(".feature-flow/state/draft/f/spec.md").write_text("# Revised\nMode: feature\n")
        changed = self.request(12, "--approve", first["approval_digest"])
        self.assertEqual(changed["status"], "planning_required")

    def test_conflicting_status_lines_do_not_start_a_consultation(self):
        ask = r'''
import sys
if sys.argv[1] == "feature-planner":
    print("architect: Which entry?\nSTATUS: done\nEVIDENCE: x\nSTATUS: ask\nASK: architect\nPLAN: QUESTIONS")
    sys.exit()
'''
        self.fx.script.write_text(ask + PREPARE + FAKE)
        result = self.request(12)
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(result["consultations"], [])

    def test_small_uses_only_the_planner_before_approval(self):
        self.fx.script.write_text(PREPARE.replace("Mode: feature", "Mode: small") + FAKE)
        result = self.request(10, route="small")
        self.assertEqual(result["agent_calls"], 1)
        self.assertEqual(result["status"], "approval_required")

    def test_planning_scout_reports_reach_the_planner(self):
        self.fx.script.write_text(PREPARE.replace(
            '    root = Path(', '    prompt = sys.stdin.read()\n'
            '    assert "Mapped existing widget checks for flow-scout" in prompt\n'
            '    assert "Mapped existing widget checks for flow-web" in prompt\n'
            '    root = Path(') + FAKE)
        result = self.request(10)
        self.assertEqual(result["planning_scouts"], 2)
        self.assertEqual(result["direct_agent_calls"], 4)

    def test_careful_consults_architect_and_honors_disabled_scouts(self):
        self.fx.extra["FLOW_SCOUTS"] = "off"
        with self.fx.repo.path(".feature-flow/commands.md").open("a") as out:
            out.write(f'Acceptance: "{sys.executable}" t.py\nAcceptance criteria: widget\n')
        self.fx.repo.commit("declare required checks")
        self.fx.script.write_text(PREPARE.replace("Mode: feature", "Mode: careful") + FAKE)
        result = self.request(10, route="careful")
        self.assertEqual(result["planning_scouts"], 0)
        self.assertEqual(result["consultations"], ["architect"])
        self.assertEqual(result["direct_agent_calls"], 3)

    def test_explore_returns_the_decision_without_building(self):
        result = self.request(10, route="explore")
        self.assertEqual(result["status"], "clarification_required")
        self.assertEqual(result["consultations"], ["po"])
        self.assertFalse(self.fx.repo.path("plans/f").exists())

    def test_fix_requires_evidence_and_builds_one_test_first_ticket(self):
        self.fx.script.write_text('print("No evidence.\\nANSWER: USER")')
        self.assertEqual(self.request(10, route="fix")["status"], "clarification_required")
        self.fx.script.write_text('''print("""# Fix: invalid total
Repro: `echo incorrect`
Touches: calc, test-calc
Cause: incorrect total
Fix: count one item once
## Evidence
Expected 1, saw 2.
""")''')
        first = self.request(10, route="fix")
        self.assertEqual(first["status"], "approval_required")
        files = list(self.fx.repo.path(first["plan"]).glob("tasks/*.md"))
        self.assertEqual(len(files), 1)
        self.assertIn("Test first: yes", files[0].read_text(encoding="utf-8"))

    def test_empty_scaffold_can_retry_after_planner_failure(self):
        self.fx.script.write_text("raise SystemExit(1)")
        self.assertEqual(self.request(16, route="small")["status"], "blocked")
        self.fx.script.write_text(PREPARE.replace("Mode: feature", "Mode: small") + FAKE)
        self.assertEqual(self.request(10, route="small")["status"], "approval_required")

    def test_approval_cannot_follow_a_new_revision_without_review(self):
        first = self.request(10)
        self.fx.repo.path("app.txt").write_text("new baseline")
        self.fx.repo.commit("new baseline")
        change = self.request(12, "--approve", first["approval_digest"])
        self.assertEqual(change["status"], "planning_required")
        self.assertEqual(change["agent_calls"], 0)
        self.assertFalse(self.fx.repo.path("plans/f").exists())
        reviewed = self.request(10)
        self.assertNotEqual(first["approval_digest"], reviewed["approval_digest"])


class RevisionTests(unittest.TestCase):
    setUp = HeadlessPlanning.setUp
    request = HeadlessPlanning.request

    def draft_error(self, *, second="Grouping: tickets, not stories, because of dependencies", review="PASS"):
        self.fx.extra["FLOW_PLAN_REVISIONS"] = "1"
        script = PREPARE.replace('    print("PLAN: READY")', r'''
    ticket = root / "tasks/01-a.md"
    (root / "tasks/02-b.md").write_text(ticket.read_text().replace("# A", "# B"))
    prompt = sys.stdin.read()
    if "Revise only the existing draft" in prompt:
        assert "Add one line" in prompt and "Done when requires evidence" in prompt
        with (root / "spec.md").open("a") as f:
            f.write(%r)
    else:
        ticket.write_text(ticket.read_text().replace("- x", "- Answer must include test results"))
    print("PLAN: READY")''' % second)
        self.fx.script.write_text(script.replace("PLAN-REVIEW: PASS", "PLAN-REVIEW: " + review) + FAKE)

    def test_grouping_and_proof_repaired_together(self):
        self.draft_error()
        result = self.request(10)
        self.assertEqual(result["status"], "approval_required")
        self.assertTrue(result["approval_digest"])
        saved = json.loads(self.fx.repo.path(result["plan_revision"]["evidence"]).read_text())
        self.assertEqual(saved["review"]["source"], "validation")
        self.assertIn("Answer must include", saved["files"]["tasks/01-a.md"])
        self.assertNotIn("plan_issues", result)

    def test_validation_spends_the_review_revision(self):
        self.draft_error(review="FAIL")
        result = self.request(12)
        self.assertEqual(result["terminal_reason"], "plan_review_failed")
        self.assertFalse(result.get("approval_digest"))

    def test_invalid_correction_stops_before_approval(self):
        self.draft_error(second="Grouping: stories, wrong")
        result = self.request(12)
        self.assertIn("plan_revision", result)
        self.assertFalse(result.get("approval_digest"))
        self.assertFalse(self.fx.repo.path(".feature-flow/state/reviewed-f.json").exists())

    def test_draft_retry_requires_opt_in(self):
        self.draft_error()
        self.fx.extra["FLOW_PLAN_REVISIONS"] = "0"
        result = self.request(12)
        self.assertNotIn("plan_revision", result)

    def revision(self, second):
        self.fx.extra["FLOW_PLAN_REVISIONS"] = "1"
        script = PREPARE.replace('    print("PLAN: READY")', r'''
    if "Missing PRIVATE" in sys.stdin.read():
        (root / "spec.md").write_text("# Revised spec\nMode: feature\n")
    print("PLAN: READY")''').replace('    print("PLAN-REVIEW: PASS")', '''
    if "Revised" in Path(".feature-flow/state/draft/f/spec.md").read_text():
        print("PLAN-REVIEW: %s")
    else:
        print("Missing PRIVATE\\nPLAN-REVIEW: FAIL")''' % second)
        self.fx.script.write_text(script + FAKE)

    def test_revised_draft_needs_new_review_and_approval(self):
        self.revision("PASS")
        result = self.request(10)
        self.assertEqual(result["status"], "approval_required")
        self.assertTrue(result["approval_digest"])
        archive = self.fx.repo.path(result["plan_revision"]["evidence"])
        saved = json.loads(archive.read_text())
        self.assertIn("Missing PRIVATE", saved["review"]["reply"])
        self.assertNotIn("Revised", saved["files"]["spec.md"])
        self.assertNotIn("PRIVATE", json.dumps(result))

    def test_interleaved_negative_reaches_the_revision_gate(self):
        from feature_flow.commands import structured
        self.revision("PASS")
        notice = 'ENGINEERING: {"action":"inform","summary":"Replayed tests","reason":"Check red evidence"}'
        text = "\n".join(["Review", notice, "Missing PRIVATE", "STATUS: fail",
                          "EVIDENCE: checked commit contents", "PLAN-REVIEW: FAIL"])
        raw = json.dumps(dict(type="result", subtype="success", is_error=False, result=text))
        reply = structured.decode("plan-reviewer", raw)
        script = self.fx.script.read_text().replace(r'print("Missing PRIVATE\nPLAN-REVIEW: FAIL")',
                                                     "print(" + repr(reply) + ")")
        self.fx.script.write_text(script)
        result = self.request(10)
        archive = json.loads(self.fx.repo.path(result["plan_revision"]["evidence"]).read_text())
        self.assertEqual(archive["review"]["reply"].strip(), reply)
        self.assertEqual(result["status"], "approval_required")
        self.assertFalse(result["feature_accepted"])
        self.assertNotIn("PRIVATE", json.dumps(result))

    def test_second_failure_stops(self):
        self.revision("FAIL")
        result = self.request(12)
        self.assertIn("plan_revision", result)
        self.assertEqual(result["terminal_reason"], "plan_review_failed")
        self.assertFalse(result.get("approval_digest"))

    def test_malformed_engineering_is_private_and_never_retried(self):
        self.fx.extra["FLOW_PLAN_REVISIONS"] = "1"
        self.fx.script.write_text(PREPARE.replace("PLAN-REVIEW: PASS", r"ENGINEERING: PRIVATE\nPLAN-REVIEW: PASS") + FAKE)
        result = self.request(12)
        self.assertNotIn("plan_revision", result)
        self.assertNotIn("PRIVATE", json.dumps(result))
        self.assertIn("PRIVATE", self.fx.repo.path(".feature-flow/state/rejected-f.json").read_text())
