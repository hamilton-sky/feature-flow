"""The extra citation proposal cannot grant a second general revision."""

import json
import os
import shutil
import unittest
from unittest import mock

from helpers import Repo
from feature_flow.commands import plan_sources, routing, run_planning
from feature_flow.commands.run_agents import Stop
from test_drive import FAKE
from test_plan_checklist import report
import test_run_planning as planning
from test_run_planning import PREPARE


class Citations(unittest.TestCase):
    def test_exact_lines_and_bounds(self):
        fix = plan_sources.append_links
        body = "one\r\ntwo"
        self.assertEqual(fix(body, "SOURCE 2 https://docs.example/a#b"), body + " https://docs.example/a#b")
        for bad in ("", "SOURCE 0 https://docs.example", "SOURCE 3 https://docs.example",
                    "SOURCE 1 file:///tmp/x", "SOURCE 1 https://docs.example extra",
                    "SOURCE 1 https://docs.example\n" * 2,
                    "\n".join(f"SOURCE 1 https://docs.example/{i}" for i in range(9))):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                fix(body, bad)

    def test_validation_or_other_failure_is_never_eligible(self):
        from feature_flow.commands import plan_checklist
        review = plan_checklist.parse(report([10]), "fail")
        self.assertTrue(plan_sources.eligible(review))
        for key in ("validation", "contract_problem", "checklist_error"):
            self.assertFalse(plan_sources.eligible(dict(review, **{key: "issue"})))
        self.assertFalse(plan_sources.eligible(plan_checklist.parse(report([10, 17]), "fail")))


class CitationWrite(unittest.TestCase):
    """The citation append is a draft edit: stale or frozen writes are refused and leave the files untouched."""

    def setUp(self):
        self.repo = Repo()
        self.addCleanup(self.repo.close)
        self.old = os.getcwd()
        self.root = self.repo.dir.resolve()
        os.chdir(str(self.root))
        self.addCleanup(os.chdir, self.old)
        self.draft = self.root / ".feature-flow/state/draft/f"
        shutil.copytree(str(self.repo.path("plans/f")), str(self.draft))
        (self.draft / "map.md").write_text("# Map: f\nAPI fact\n", encoding="utf-8")
        self.repo.commit("draft")
        self.agents = mock.Mock(result={"plan_revision": {}})
        self.agents.call.return_value = "SOURCE 2 https://docs.example/api\nPLAN: READY\n"

    def correct(self):
        digest = routing.digest(self.draft, "f")
        self.review = {"reviewed_digest": digest, "checks": [{}] * 10 + [{"evidence": "uncited"}]}
        run_planning.correct_sources(self.root, "f", self.draft, self.agents, "feature", self.review,
                                     self.repo.head())

    def unaccept(self):
        shutil.rmtree(str(self.repo.path("plans/f")))
        self.repo.commit("no accepted plan")

    def snapshot(self):
        return {p.name: p.read_bytes() for p in self.draft.rglob("*") if p.is_file()}

    def test_an_edit_during_the_append_is_refused_and_nothing_is_written(self):
        self.unaccept()
        real = plan_sources.append_links

        def racing(original, text):
            (self.draft / "spec.md").write_text("# Spec\nedited by someone else\n", encoding="utf-8")
            return real(original, text)

        before = self.snapshot()
        with mock.patch.object(plan_sources, "append_links", racing), mock.patch.object(
                run_planning, "review_draft") as review:
            with self.assertRaises(Stop) as stopped:
                self.correct()
        self.assertIn("changed during citation correction", str(stopped.exception))
        review.assert_not_called()
        self.assertEqual(self.snapshot(), dict(before, **{"spec.md": b"# Spec\nedited by someone else\n"}))
        self.assertNotIn(b"docs.example", (self.draft / "map.md").read_bytes())

    def test_an_unchanged_draft_gets_its_links(self):
        self.unaccept()
        with mock.patch.object(run_planning, "review_draft") as review:
            self.correct()
        review.assert_called_once()
        self.assertIn(b"https://docs.example/api", (self.draft / "map.md").read_bytes())

    def test_an_accepted_plan_keeps_its_draft_frozen(self):
        before = self.snapshot()
        with mock.patch.object(run_planning, "review_draft") as review:
            with self.assertRaises(Stop) as stopped:
                self.correct()
        self.assertIn("accepted", str(stopped.exception))
        review.assert_not_called()
        self.assertEqual(self.snapshot(), before)

    def test_a_diagnosis_never_overwrites_an_existing_draft(self):
        self.agents.call.return_value = "# Fix: x\n"
        with mock.patch.object(run_planning.fixer, "build", return_value=({"spec.md": "new"}, None)), \
                mock.patch.object(run_planning.fixer, "parse", return_value={"evidence": "e"}), \
                mock.patch.object(run_planning.commands, "project", return_value=self.repo.path("spec.md")):
            before = self.snapshot()
            with self.assertRaises(Stop):
                run_planning.diagnose(self.root, "f", self.draft, self.agents)
        self.assertEqual(self.snapshot(), before)


class Correction(unittest.TestCase):
    setUp = planning.HeadlessPlanning.setUp
    request = planning.HeadlessPlanning.request

    def scenario(self, final=(), edit="pass", enabled="1"):
        self.fx.extra.update(FLOW_PLAN_CHECKLIST="1", FLOW_PLAN_REVISIONS="1", FLOW_PLAN_DOCS_FIX=enabled)
        script = PREPARE.replace('    (root / "spec.md").write_text', r'''
    prompt = sys.stdin.read()
    if "Read-only citation correction" in prompt:
        assert "PRIVATE evidence for 10" in prompt
        %s
        print("SOURCE 2 https://docs.example/api\nPLAN: READY")
        sys.exit()
    (root / "spec.md").write_text''' % edit).replace('    print("PLAN: READY")', r'''
    if "Revise only" in prompt:
        (root / "map.md").write_text("# Map: f\nAPI fact\n")
    print("PLAN: READY")''').replace('    print("PLAN-REVIEW: PASS")', '''
    body = Path(".feature-flow/state/draft/f/map.md").read_text()
    if "docs.example" in body:
        assert "CHECK 10 FAIL PRIVATE" in sys.stdin.read()
        print(%r)
    elif "API fact" in body:
        print(%r)
    else:
        print(%r)''' % (report(final) + "\nPLAN-REVIEW: " + ("FAIL" if final else "PASS"),
                         report([10]) + "\nPLAN-REVIEW: FAIL", report([10, 17]) + "\nPLAN-REVIEW: FAIL"))
        self.fx.script.write_text(script + FAKE)

    def test_independent_review_and_human_gate(self):
        self.scenario()
        result = self.request(10)
        self.assertEqual(result["status"], "approval_required")
        self.assertEqual(result["execution_policy"]["FLOW_PLAN_DOCS_FIX"], "1")
        self.assertNotIn("PRIVATE", json.dumps(result))
        saved = result["plan_revision"]["docs_fix"]
        archive = json.loads(self.fx.repo.path(saved["evidence"]).read_text())
        self.assertEqual(archive["review"]["remaining"], [10])
        self.assertNotIn("docs.example", archive["files"]["map.md"])
        receipt = json.loads(self.fx.repo.path(".feature-flow/state/reviewed-f.json").read_text())
        self.assertEqual(receipt["corrected"], [10])
        self.assertNotEqual(receipt["digest"], saved["previous_digest"])
        self.assertTrue(result["approval_digest"])

    def test_final_rejection_is_terminal(self):
        self.scenario(final=[10])
        result = self.request(12)
        self.assertIn("docs_fix", result["plan_revision"])
        self.assertFalse(result.get("approval_digest"))
        self.assertEqual(result["terminal_reason"], "plan_review_failed")
        self.assertFalse(self.fx.repo.path(".feature-flow/state/reviewed-f.json").exists())

    def test_proposal_cannot_change_ticket(self):
        self.scenario(edit='(root / "tasks/01-a.md").write_text("changed")')
        result = self.request(12)
        self.assertFalse(result.get("approval_digest"))
        self.assertNotIn("docs.example", self.fx.repo.path(".feature-flow/state/draft/f/map.md").read_text())

    def test_disabled(self):
        self.scenario(enabled="0")
        self.assertNotIn("docs_fix", self.request(12)["plan_revision"])
