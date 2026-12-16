"""Routes, decisions and changes of version 2 evidence show in progress, replay, the report, eval and the Flow
section, and a version 1 run shows what it showed before."""

import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest

from helpers import ROOT, Repo

sys.path.insert(0, str(ROOT))
from feature_flow.infra import state
from feature_flow.infra.block_evidence import KEY, digest, encode
from feature_flow.commands import evaluate, report
from feature_flow.commands.block_mcp_schemas import OUTPUT_SCHEMAS
from feature_flow.pages import flow_plan

LOG = "2026-10-23T10:00:00Z,-,START\n2026-10-23T10:01:00Z,01,BUILD\n"
ADOPTED, REFUSED, WAITING = (digest(name) for name in (b"adopted", b"refused", b"waiting"))


class Views(unittest.TestCase):
    def setUp(self):
        self.repo = Repo(local=False)
        self.addCleanup(self.repo.close)
        self.path = self.repo.path(".feature-flow/state/flow-f.state")

    def cli(self, *args):
        env = {k: v for k, v in os.environ.items() if not k.startswith("FLOW_")}
        env.update(PYTHONPATH=str(ROOT), PYTHONDONTWRITEBYTECODE="1")
        done = subprocess.run([sys.executable, "-m", "feature_flow", *args], cwd=self.repo.dir, env=env,
                              capture_output=True, text=True, timeout=30)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout

    def record(self, checkpoint):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        state.save(self.path, {KEY: encode(checkpoint)})
        self.path.with_suffix(".trust").write_text(
            json.dumps({self.path.relative_to(self.repo.dir).as_posix(): digest(self.path.read_bytes())}),
            encoding="utf-8")
        self.path.with_suffix(".log").write_text(LOG, encoding="utf-8")

    def checkpoint(self, version):
        head = self.repo.head()
        data = dict(version=version, mode="careful", path="plans/f", initial_revision=head, plan_revision=head,
                    flow_digest=digest(b"flow"), commands_digest=digest(b"commands"), spec_digest=None,
                    checks=[], revisions=[], next_action="Continue with the next ticket.")
        if version == 2:
            route = dict(step="auth-touch", boundary="after_review", ticket="01", kind="when", selected="then",
                         by="script", reason="The ticket touches src/auth/.", plan_revision=head)
            data.update(auto=False, pending=[], routes=[
                dict(sequence=1, **route),
                dict(sequence=3, **{**route, "step": "next-move", "boundary": "on_fail", "ticket": "02",
                                    "kind": "decide", "selected": "rebuild", "by": "flow-architect"})],
                changes=[dict(sequence=2, digest=ADOPTED, outcome="adopted", by="script", summary="A check.",
                              old_revision=head, new_revision=None, **{"class": "stricter"}),
                         dict(sequence=4, digest=REFUSED, outcome="refused", by="script", summary="Too loose.",
                              old_revision=head, new_revision=None, **{"class": "looser"}),
                         dict(sequence=5, digest=WAITING, outcome="pending", by="script", summary="A ticket.",
                              old_revision=head, new_revision=None, **{"class": "scope"})])
            data["pending"] = [dict(step="again", ticket="02", kind="decide", by="flow-architect",
                                    options=["rebuild", "halt"], default="halt", asked=1, lane=None)]
        return data

    def section(self):
        top = self.repo.dir
        state_, summary, sections = flow_plan.build_section(top / "plans" / "f", top, "f")
        return state_, next(item["markdown"] for item in sections if item["title"] == "Flow")

    def in_repo(self, call):
        cwd = os.getcwd()
        os.chdir(str(self.repo.dir))
        try:
            return call()
        finally:
            os.chdir(cwd)

    def test_damaged_pending_choice_prompts_inspection_instead_of_rendering_a_decision(self):
        record = self.checkpoint(2)
        record["pending"][0]["ticket"] = ["invalid"]
        self.record(record)
        top = self.repo.dir
        _, _, sections = flow_plan.build_section(top / "plans" / "f", top, "f")
        self.assertIn("Inspect", sections[0]["activity"]["next"])
        self.assertNotIn("invalid", str(sections[0]["activity"]))

    def test_progress_and_replay_show_routes_and_changes_in_order(self):
        self.record(self.checkpoint(2))
        progress = json.loads(self.cli("blocks", "progress", "f"))
        self.assertEqual([r["step"] for r in progress["routes"]], ["auth-touch", "next-move"])
        self.assertEqual([c["outcome"] for c in progress["changes"]], ["adopted", "refused", "pending"])
        self.assertEqual([d["step"] for d in progress["pending"]["decisions"]], ["again"])
        change = progress["pending"]["change"]
        self.assertEqual((change["digest"], change["class"], change["summary"]), (WAITING, "scope", "A ticket."))
        self.assertEqual(change["approve"], "feature-flow blocks propose f --approve " + WAITING)
        self.assertEqual(change["discard"], "feature-flow blocks propose f --discard " + WAITING)
        self.assertEqual(progress["current_step"], "again")
        events = json.loads(self.cli("blocks", "replay", "f"))["events"]
        self.assertEqual([(e["sequence"], e["kind"]) for e in events],
                         [(1, "route"), (2, "change"), (3, "route"), (4, "change"), (5, "change")])
        self.assertEqual(events[0]["route_kind"], "when")
        self.assertEqual(events[2]["by"], "flow-architect")
        self.assertEqual((events[1]["digest"], events[1]["class"]), (ADOPTED, "stricter"))
        if importlib.util.find_spec("jsonschema"):
            import jsonschema
            jsonschema.validate(progress, OUTPUT_SCHEMAS["progress"])
            jsonschema.validate(json.loads(self.cli("blocks", "replay", "f")), OUTPUT_SCHEMAS["replay"])

    def test_current_step_is_the_latest_route_when_nothing_waits(self):
        data = self.checkpoint(2)
        data["pending"] = []
        data["changes"] = data["changes"][:2]
        self.record(data)
        progress = json.loads(self.cli("blocks", "progress", "f"))
        self.assertEqual((progress["pending"], progress["current_step"]),
                         ({"decisions": [], "change": None}, "next-move"))

    def test_the_report_has_a_block_flow_part(self):
        self.record(self.checkpoint(2))
        out, err = io.StringIO(), io.StringIO()
        self.assertEqual(self.in_repo(lambda: report.main(["f"], out, err)), 0, err.getvalue())
        text = out.getvalue()
        self.assertIn("Block Flow", text)
        self.assertIn("route auth-touch -> then by script (ticket 01)", text.splitlines())
        self.assertIn("route next-move -> rebuild by flow-architect (ticket 02)", text.splitlines())
        self.assertIn("change stricter %s adopted" % ADOPTED[:12], text.splitlines())
        self.assertIn("change scope %s pending" % WAITING[:12], text.splitlines())

    def test_eval_json_has_a_block_flow_object(self):
        self.record(self.checkpoint(2))
        with tempfile.TemporaryDirectory() as home:
            out, err = io.StringIO(), io.StringIO()
            self.assertEqual(self.in_repo(lambda: evaluate.main(["f", "--claude-home", home], out, err)), 0,
                             err.getvalue())
        record = json.loads((self.repo.dir / "plans" / "f" / "eval.json").read_text(encoding="utf-8"))
        self.assertEqual(record["block_flow"], {
            "routes": {"total": 2, "by": {"script": 1, "flow-architect": 1}},
            "changes": {"total": 3, "by_outcome": {"adopted": 1, "refused": 1, "pending": 1},
                        "by_class": {"stricter": 1, "looser": 1, "scope": 1}}})

    def test_the_flow_section_lists_decisions_changes_and_routes(self):
        self.record(self.checkpoint(2))
        state_, text = self.section()
        self.assertEqual(state_, "current")
        for line in ("Current step  again", "Decision  again", "Answered by  flow-architect",
                     "Options  rebuild, halt", "Default  halt", "Change  " + WAITING[:12], "Class  scope",
                     "Outcome  pending", "Digest  " + WAITING, "Outcome  refused", "Route  auth-touch",
                     "Selected  then", "By  script", "Reason  The ticket touches src/auth/.",
                     "feature-flow blocks propose f --approve " + WAITING,
                     "feature-flow blocks propose f --discard " + WAITING):
            self.assertIn(line, text)
        self.assertNotIn("--approve " + ADOPTED, text)

    def test_version_1_evidence_shows_none_of_it(self):
        self.record(self.checkpoint(1))
        progress = json.loads(self.cli("blocks", "progress", "f"))
        for key in ("routes", "changes", "pending", "current_step"):
            self.assertNotIn(key, progress)
        events = json.loads(self.cli("blocks", "replay", "f"))["events"]
        self.assertEqual(events, [])
        out, err = io.StringIO(), io.StringIO()
        self.assertEqual(self.in_repo(lambda: report.main(["f"], out, err)), 0, err.getvalue())
        self.assertNotIn("Block Flow", out.getvalue())
        text = self.section()[1]
        for label in ("Current step  ", "Decision  ", "Route  ", "Change  ", "Answered by  "):
            self.assertNotIn(label, text)
        with tempfile.TemporaryDirectory() as home:
            self.assertEqual(self.in_repo(lambda: evaluate.main(["f", "--claude-home", home], io.StringIO(),
                                                                io.StringIO())), 0)
        record = json.loads((self.repo.dir / "plans" / "f" / "eval.json").read_text(encoding="utf-8"))
        self.assertNotIn("block_flow", record)


if __name__ == "__main__":
    unittest.main()
