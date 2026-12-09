"""Story 5: a run proposes a change to its own flow; a ratchet sorts it (stricter, scope, looser, forbidden)."""

import copy
import json
import re
import unittest

import dynflow_support as s

T1, T2, T3 = "plans/f/tasks/01-a.md", "plans/f/tasks/02-b.md", "plans/f/tasks/03-c.md"


def stricter_run(test, tickets=(("01-a", "A", "—", ()), ("02-b", "B", "01", ())), auto=False, flow=None):
    run = s.Run(test, tickets=tickets, checks=("migration",),
                flow=flow or s.flow_with([], adopt="stricter"))
    run.start(auto=auto)
    return run


def with_step(run, step):
    flow = copy.deepcopy(run.read_flow())
    s.append_step(flow, copy.deepcopy(step))
    return flow


def without_step(run, step_id):
    flow = copy.deepcopy(run.read_flow())
    flow["steps"] = [step for step in flow["steps"] if step["id"] != step_id]
    for step in flow["steps"]:
        for key in ("steps", "then"):
            inputs = step.get("inputs", {})
            if isinstance(inputs.get(key), list) and step_id in inputs[key]:
                inputs[key].remove(step_id)
    return flow


def proposal(flow, tickets=None, reason="The run wants this change."):
    doc = {"reason": reason, "flow": flow}
    if tickets:
        doc["tickets"] = tickets
    return doc


def class_event(run, name, digest, outcome):
    return run.has_event("BLOCK-CHANGE-%s %s %s" % (name, digest[:12], outcome))


@s.requires_blocks
class RunProposesChange(unittest.TestCase):
    # In a run whose approved flow says `"adopt": "stricter"`, a proposal that adds a `run_check` registered in
    # `commands.md` is adopted at once: `propose` prints `CHANGE stricter <digest>` then `ADOPTED stricter
    # <digest>`, commits `flow.json`, and the next ticket runs the check.
    def test_a_stricter_proposal_is_adopted_at_once(self):
        run = stricter_run(self)
        head = run.repo.head()
        new = with_step(run, s.check_step("migration"))
        code, out = run.propose(proposal(new))
        self.assertEqual(code, 0, out)
        kind, digest = s.digest_of(out)
        self.assertEqual(kind, "stricter", out)
        self.assertRegex(out, r"(?m)^CHANGE stricter %s$" % digest)
        self.assertRegex(out, r"(?m)^ADOPTED stricter %s$" % digest)
        self.assertNotEqual(run.repo.head(), head)
        self.assertEqual(run.repo.porcelain(), "")
        self.assertEqual(json.loads(run.repo.git("show", "HEAD:plans/f/flow.json")), new)
        self.assertIn(digest[:12], run.repo.git("log", "-1", "--format=%s"))
        self.assertTrue(run.drive_to_end().startswith("DONE"))
        self.assertIn("migration", run.marks())
        self.assertTrue(class_event(run, "STRICTER", digest, "adopted"), run.log())

    # A proposal that adds a ticket prints `CHANGE scope <digest>` and `APPROVAL <digest>` and commits nothing;
    # `next` exits 1 with a `STOP` saying a Block Flow change waits for the user's yes, even under auto;
    # `feature-flow blocks propose <feature> --approve <digest>` commits the new ticket and `flow.json`, and the
    # run builds the new ticket in its graph order.
    def test_a_scope_proposal_waits_for_the_users_yes_and_the_approved_ticket_is_built(self):
        run = stricter_run(self, tickets=(("01-a", "A", "—", ()),), auto=True)
        head = run.repo.head()
        new = with_step(run, s.check_step("migration"))
        code, out = run.propose(proposal(new, {"02-b.md": s.Run.ticket("B", "01")}))
        self.assertEqual(code, 0, out)
        kind, digest = s.digest_of(out)
        self.assertEqual(kind, "scope", out)
        self.assertRegex(out, r"(?m)^APPROVAL %s$" % digest)
        self.assertNotIn("ADOPTED", out)
        self.assertEqual(run.repo.head(), head)
        code, out = run.next()
        self.assertEqual(code, 1, out)
        self.assertTrue(out.startswith("STOP"), out)
        self.assertIn("Block Flow change", out)
        self.assertTrue(class_event(run, "SCOPE", digest, "pending"), run.log())
        code, out = run.call("propose", "approval=%s" % digest)
        self.assertEqual(code, 0, out)
        self.assertIn("COMMITTED Block Flow change %s" % digest, out)
        self.assertNotEqual(run.repo.head(), head)
        self.assertIn("plans/f/tasks/02-b.md", run.repo.git("show", "--name-only", "--format=", "HEAD"))
        self.assertEqual(run.repo.porcelain(), "")
        self.assertEqual(json.loads(run.repo.git("show", "HEAD:plans/f/flow.json")), new)
        self.assertTrue(class_event(run, "SCOPE", digest, "approved"), run.log())
        self.assertTrue(run.drive_to_end().startswith("DONE"))
        built = [text for who, text in run.log_events() if text == "BUILD"]
        self.assertEqual([who for who, text in run.log_events() if text == "BUILD"], ["01", "02"])
        self.assertEqual(len(built), 2)

    # `--discard <digest>` restores the files.
    def test_discarding_a_waiting_scope_proposal_restores_the_files(self):
        run = stricter_run(self, tickets=(("01-a", "A", "—", ()),))
        head = run.repo.head()
        code, out = run.propose(proposal(run.read_flow(), {"02-b.md": s.Run.ticket("B", "01")}))
        self.assertEqual(code, 0, out)
        kind, digest = s.digest_of(out)
        self.assertEqual(kind, "scope", out)
        code, out = run.call("propose", "discard=%s" % digest)
        self.assertEqual(code, 0, out)
        self.assertIn("DISCARDED Block Flow change %s" % digest, out)
        self.assertEqual(run.repo.head(), head)
        self.assertEqual(run.repo.porcelain(), "")
        self.assertFalse((run.dir / T2).exists())
        self.assertTrue(class_event(run, "SCOPE", digest, "discarded"), run.log())
        code, out = run.next(0)
        self.assertTrue(out.startswith("BUILD %s " % T1), out)

    # The same, through `feature-flow blocks propose` (the CLI wrapper of the trusted runner).
    def test_the_blocks_propose_cli_previews_and_approves_by_digest(self):
        run = stricter_run(self, tickets=(("01-a", "A", "—", ()),))
        head = run.repo.head()
        path = run.tmp_file("proposal.json", json.dumps(
            proposal(run.read_flow(), {"02-b.md": s.Run.ticket("B", "01")})))
        code, out, err = run.blocks("propose", "f", path, session=True)
        self.assertEqual(code, 0, out + err)
        found = re.search(r"(?m)^APPROVAL ([0-9a-f]{64})$", out)
        self.assertIsNotNone(found, out)
        digest = found[1]
        self.assertEqual(run.repo.head(), head)
        code, out, err = run.blocks("propose", "f", "--approve", digest, session=True)
        self.assertEqual(code, 0, out + err)
        self.assertIn("COMMITTED Block Flow change %s" % digest, out)
        self.assertIn("plans/f/tasks/02-b.md", run.repo.git("show", "--name-only", "--format=", "HEAD"))

    # Under auto, a looser proposal (one that removes an appended step) prints `REFUSED looser <digest>: ...` and
    # exits 1; the run goes on with the flow it had.
    def test_a_looser_proposal_is_refused_under_auto(self):
        flow = s.flow_with([s.check_step("migration")], adopt="stricter")
        run = stricter_run(self, auto=True, flow=flow)
        head = run.repo.head()
        code, out = run.propose(proposal(without_step(run, "migration-check")))
        self.assertEqual(code, 1, out)
        found = re.search(r"(?m)^REFUSED looser ([0-9a-f]{64}): ", out)
        self.assertIsNotNone(found, out)
        self.assertEqual(run.repo.head(), head)
        self.assertEqual(run.read_flow(), flow)
        self.assertTrue(class_event(run, "LOOSER", found[1], "refused"), run.log())
        code, out = run.next(0)
        self.assertTrue(out.startswith("BUILD %s " % T1), out)

    # A forbidden proposal (one that appends a `command` step, edits a template step, names an unregistered check,
    # or adds a ticket with a `Floor:` line) prints `REFUSED forbidden <digest>: ...` and exits 1, in every mode,
    # with or without auto.
    def test_forbidden_proposals_are_always_refused(self):
        command = {"id": "shell-step", "type": "command", "version": 1, "at": "after_build",
                   "inputs": {"shell": "echo hi", "timeout_seconds": 1}, "reason": "A shell line."}
        cases = {
            "command step": lambda run: proposal(with_step(run, command)),
            "unregistered check": lambda run: proposal(with_step(run, s.check_step("nope"))),
            "template step edited": lambda run: proposal(self.edited(run)),
            "ticket with a Floor line": lambda run: proposal(
                run.read_flow(), {"02-b.md": s.Run.ticket("B", "01", ["Floor: allow flow-edit"])}),
        }
        for auto in (False, True):
            for name, make in cases.items():
                with self.subTest(case=name, auto=auto):
                    run = stricter_run(self, tickets=(("01-a", "A", "—", ()),), auto=auto)
                    head = run.repo.head()
                    code, out = run.propose(make(run))
                    self.assertEqual(code, 1, out)
                    found = re.search(r"(?m)^REFUSED forbidden ([0-9a-f]{64}): \S", out)
                    self.assertIsNotNone(found, out)
                    self.assertEqual(run.repo.head(), head)
                    self.assertTrue(class_event(run, "FORBIDDEN", found[1], "refused"), run.log())
                    code, out = run.next(0)
                    self.assertTrue(out.startswith("BUILD %s " % T1), out)

    @staticmethod
    def edited(run):
        flow = copy.deepcopy(run.read_flow())
        s.step_of(flow, "build")["reason"] += " Changed mid-run."
        return flow


if __name__ == "__main__":
    unittest.main()
