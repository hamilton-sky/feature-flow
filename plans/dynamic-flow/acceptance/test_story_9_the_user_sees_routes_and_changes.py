"""Story 9: every route and change is in the run's records and on the page."""

import json
import re
import subprocess
import sys
import tempfile
import unittest

import dynflow_support as s

T1, T2 = "plans/f/tasks/01-a.md", "plans/f/tasks/02-b.md"
FAIL = "SPEC\n\n1. blocker work-02-b.txt: wrong - write it again\n\nREVIEW: FAIL\n"
_cache = {}


def scenario(test):
    """One version 2 run, built once: ticket 01 touches src/auth/ (a route), a stricter change is adopted, and
    ticket 02 fails twice and waits at the decision `next-move`."""
    if "run" in _cache:
        return _cache["run"]
    holder = unittest.TestCase()
    run = s.Run(holder, checks=("migration",), flow=s.example_flow(adopt="stricter"))
    run.start()
    new = run.read_flow()
    s.append_step(new, s.check_step("migration"))
    code, out = run.propose({"reason": "A migration check.", "flow": new})
    assert code == 0 and "ADOPTED stricter" in out, out
    run.pass_ticket(T1, {"src/auth/login.py": "def login():\n    return True\n"})
    out = run.lookahead  # the BUILD line of ticket 02, handed out when ticket 01 was resolved
    for attempt in range(2):
        if attempt:
            code, out = run.next(0)
        assert out.startswith("BUILD %s " % T2), out
        run.build(T2)
        run.next(0)
        run.verdict(FAIL)
    code, out = run.next(0)
    assert out.startswith("DECIDE flow-architect"), out
    _cache["run"] = run
    _cache["holder"] = holder
    return run


def tearDownModule():
    holder = _cache.get("holder")
    if holder is not None:
        holder.doCleanups()


@s.requires_blocks
class RoutesAndChangesAreVisible(unittest.TestCase):
    # For a run with version 2 evidence, `feature-flow blocks progress <feature>` includes `routes`, `changes`,
    # `pending` and `current_step`; ...
    def test_progress_has_routes_changes_pending_and_the_current_step(self):
        data = scenario(self).progress()
        for key in ("routes", "changes", "pending", "current_step"):
            self.assertIn(key, data)
        route = next(r for r in data["routes"] if r["step"] == "auth-touch" and r["selected"] == "then")
        for key in ("sequence", "boundary", "ticket", "kind", "selected", "by", "reason", "plan_revision"):
            self.assertIn(key, route)
        self.assertEqual((route["kind"], route["by"], route["boundary"]), ("when", "script", "after_review"))
        self.assertEqual([c["class"] for c in data["changes"]], ["stricter"])
        self.assertEqual([c["outcome"] for c in data["changes"]], ["adopted"])
        self.assertRegex(data["changes"][0]["digest"], r"^[0-9a-f]{64}$")
        self.assertEqual([d["step"] for d in data["pending"]["decisions"]], ["next-move"])
        self.assertEqual(data["current_step"], "next-move")

    # ... `feature-flow blocks replay <feature>` lists route and change events in sequence order with the plan's
    # other events.
    def test_replay_lists_route_and_change_events_in_sequence_order(self):
        run = scenario(self)
        code, out, err = run.blocks("replay", "f")
        self.assertEqual(code, 0, err)
        events = json.loads(out)["events"]
        routes = [e for e in events if e["kind"] == "route"]
        changes = [e for e in events if e["kind"] == "change"]
        self.assertTrue(routes and changes, events)
        self.assertIn("auth-touch", {e["step"] for e in routes})
        for key in ("sequence", "step", "boundary", "ticket", "route_kind", "selected", "by", "reason"):
            self.assertIn(key, routes[0])
        for key in ("sequence", "digest", "class", "outcome", "by", "summary"):
            self.assertIn(key, changes[0])
        sequences = [e["sequence"] for e in events if "sequence" in e]
        self.assertEqual(sequences, sorted(sequences))
        self.assertTrue([e for e in events if e["kind"] not in ("route", "change")], "the plan's other events")

    # `feature-flow report <feature>` prints a `Block Flow` part with one line per route (step, selected, by,
    # ticket) and one per change (class, digest prefix, outcome).
    def test_report_has_a_block_flow_part(self):
        run = scenario(self)
        code, out, err = s.cli(run.dir, "report", "f")
        self.assertEqual(code, 0, err)
        self.assertIn("Block Flow", out)
        self.assertRegex(out, r"(?m)^\s*route auth-touch -> then by script \(ticket 01\)$")
        self.assertRegex(out, r"(?m)^\s*change stricter [0-9a-f]{12} adopted$")

    # `flow-status.py <feature> --eval` writes a `block_flow` object into `eval.json` with route counts by who
    # decided and change counts by outcome.
    def test_eval_has_a_block_flow_object(self):
        run = scenario(self)
        with tempfile.TemporaryDirectory() as out_dir, tempfile.TemporaryDirectory() as claude_home:
            done = subprocess.run(
                [sys.executable, str(s.ROOT / "scripts" / "flow-status.py"), "f", "--eval", "--out", out_dir,
                 "--claude-home", claude_home],
                cwd=str(run.dir), capture_output=True, text=True, timeout=120)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            record = json.loads(open(out_dir + "/eval.json", encoding="utf-8").read())
        flow = record["block_flow"]
        self.assertEqual(flow["routes"]["total"], sum(flow["routes"]["by"].values()))
        self.assertGreaterEqual(flow["routes"]["by"]["script"], 2)
        self.assertEqual(flow["changes"]["total"], 1)
        self.assertEqual(flow["changes"]["by_outcome"], {"adopted": 1})
        self.assertEqual(flow["changes"]["by_class"], {"stricter": 1})

    # `feature_flow.pages.flow_plan.flow_markdown(...)` (the text of the Build step's Flow section; `build_section`
    # marks the step current) prints labelled literal blocks. For a run with version 2 evidence: `Current step`
    # (...), per pending decision `Decision`, `Ticket`, `Answered by`, `Options` and `Default`; per change `Change`,
    # `Class`, `Outcome`, `Digest` ...; per route `Route`, `Selected`, `By` and `Reason`.
    def test_the_flow_section_shows_decisions_changes_and_routes(self):
        run = scenario(self)
        text = flow_section(run)
        digest = run.progress()["changes"][0]["digest"]
        self.assertIn("Current step  next-move", text)
        self.assertIn("Decision  next-move", text)
        self.assertRegex(text, r"(?m)^Ticket  \S*02")
        self.assertIn("Answered by  flow-architect", text)
        options = next(line for line in text.splitlines() if line.startswith("Options  "))
        for option in ("rebuild", "consult", "halt"):
            self.assertIn(option, options)
        self.assertIn("Default  halt", text)
        self.assertIn("Change  %s" % digest[:12], text)
        self.assertIn("Class  stricter", text)
        self.assertIn("Outcome  adopted", text)
        self.assertIn("Digest  %s" % digest, text)
        self.assertIn("Route  auth-touch", text)
        self.assertIn("Selected  then", text)
        self.assertIn("By  script", text)
        self.assertRegex(text, r"(?m)^Reason  \S")

    # A waiting change shows the two commands that approve or discard it.
    def test_a_waiting_change_shows_the_approve_and_discard_commands(self):
        run = s.Run(self, tickets=(("01-a", "A", "—", ()),), flow=s.flow_with([], adopt="stricter"))
        run.start()
        code, out = run.propose({"reason": "One more ticket.", "flow": run.read_flow(),
                                 "tickets": {"02-b.md": s.Run.ticket("B", "01")}})
        self.assertEqual(code, 0, out)
        kind, digest = s.digest_of(out)
        self.assertEqual(kind, "scope")
        text = flow_section(run)
        self.assertIn("Class  scope", text)
        self.assertIn("Outcome  pending", text)
        self.assertIn("Digest  %s" % digest, text)
        self.assertIn("feature-flow blocks propose f --approve %s" % digest, text)
        self.assertIn("feature-flow blocks propose f --discard %s" % digest, text)

    # A run with version 1 evidence shows exactly what 0.49.0 showed.
    def test_version_1_evidence_shows_none_of_the_new_labels(self):
        one = (("01-a", "A", "—", ()),)
        v1 = s.Run(self, tickets=one, flow=s.mode_flow("careful", version=1))
        v1.start()
        self.assertTrue(v1.drive_to_end().startswith("DONE"))
        old = flow_section(v1)
        new = flow_section(scenario(self))
        for label in ("Current step  ", "Decision  ", "Route  ", "Change  ", "Class  ", "Answered by  "):
            self.assertNotIn(label, old)
            self.assertIn(label, new)


def flow_section(run):
    sys.path.insert(0, str(s.ROOT))
    from feature_flow.pages import flow_plan

    state, summary, sections = flow_plan.build_section(run.dir / "plans" / "f", run.dir, "f")
    return next(section["markdown"] for section in sections if section["title"] == "Flow")


if __name__ == "__main__":
    unittest.main()
