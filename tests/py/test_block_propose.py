"""`blocks propose`: a run proposes a change to its own flow and the ratchet sorts it."""

import copy
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from helpers import ROOT, Repo

sys.path.insert(0, str(ROOT))

from feature_flow.infra.block_evidence import read_progress
from feature_flow.plan.block_modes import mode_flow
from feature_flow.plan.block_modes_v3 import mode_flow_v3

FLOW = "plans/f/flow.json"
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
)


def routed(command="compat"):
    """A `when` hung after every build that always routes to a registered check: the two steps a run appends."""
    return [
        {"id": command + "-when", "type": "when", "version": 2, "at": "after_build",
         "inputs": {"condition": {"mode": "fix"}, "then": [command + "-check"]},
         "reason": "Always look at the %s behaviour." % command},
        {"id": command + "-check", "type": "run_check", "version": 1, "inputs": {"check_id": command},
         "reason": "Verify the %s behaviour of the ticket." % command},
    ]


def append(flow, step):
    if "at" in step:
        owner = next(item for item in flow["steps"] if item["id"] == "tickets")
        owner["inputs"]["steps"].append(step["id"])
    flow["steps"].append(step)
    return flow


@unittest.skipUnless(importlib.util.find_spec("jsonschema"), "requires the optional blocks extra")
class BlockPropose(unittest.TestCase):
    def setUp(self):
        self.repo = Repo()
        self.addCleanup(self.repo.close)
        self.token = None
        self.trust = "new"
        self.homes = {}
        self.environment = {}
        for name in ("CLAUDE_HOME", "AGENTS_HOME", "FEATURE_FLOW_HOME", "PROPOSALS"):
            directory = tempfile.TemporaryDirectory()
            self.addCleanup(directory.cleanup)
            self.homes[name] = directory.name
        self.proposals = Path(self.homes.pop("PROPOSALS"))
        shutil.copy(ROOT / "scripts" / "flow-trust.py", self.repo.path("scripts"))
        py = sys.executable
        self.repo.path("plans/f/commands.md").write_text(
            "# Commands\n\nMode: fix\nBlock check compat: `\"%s\" verify_feature.py compat`\n"
            "Block check boundary: `\"%s\" verify_feature.py boundary`\n" % (py, py), encoding="utf-8")
        self.repo.path("verify_feature.py").write_text(VERIFY, encoding="utf-8")
        self.repo.commit("approve the commands")

    # ---- the harness ----------------------------------------------------

    def env(self):
        env = {key: value for key, value in os.environ.items() if not key.startswith("FLOW_")}
        env.update(self.homes, FLOW_TRUST=self.trust)
        env.update(self.environment)
        if self.token:
            env["FLOW_SESSION"] = self.token
        return env

    def run_flow(self, *args, want=0):
        result = subprocess.run(
            [sys.executable, "-I", "scripts/flow-trust.py", "f", *args], cwd=self.repo.dir, env=self.env(),
            text=True, capture_output=True, timeout=90)
        self.assertEqual(result.returncode, want, (result.stdout, result.stderr))
        lines = result.stdout.splitlines()
        if lines and lines[0].startswith("TRUST "):
            self.trust = lines.pop(0).split()[1]
        return "\n".join(lines)

    def blocks_cli(self, *args):
        env = self.env()
        env.update(PYTHONPATH=str(ROOT), PYTHONDONTWRITEBYTECODE="1")
        result = subprocess.run([sys.executable, "-m", "feature_flow", "blocks", *args], cwd=self.repo.dir,
                                env=env, text=True, capture_output=True, timeout=90)
        for line in result.stdout.splitlines():
            found = re.search(r"\bTRUST ([0-9a-f]{16}\.[0-9a-f]{16})$", line)
            if found:
                self.trust = found[1]
        return result

    def start(self, flow, auto=False):
        self.repo.path(FLOW).write_text(json.dumps(flow, indent=2) + "\n", encoding="utf-8")
        self.repo.commit("plan(f): approve flow")
        if auto:
            self.environment["FLOW_AUTO"] = "1"
        output = self.run_flow("start")
        self.assertTrue(output.startswith("OK "), output)
        self.token = output.split()[1]
        self.initial = self.repo.head()

    @staticmethod
    def base(*steps, adopt=True):
        flow = mode_flow("fix")
        flow["version"] = 2
        if adopt:
            flow["adopt"] = "stricter"
        for step in steps:
            append(flow, copy.deepcopy(step))
        return flow

    @staticmethod
    def append_all(flow, steps):
        for step in steps:
            append(flow, copy.deepcopy(step))
        return flow

    def flow_file(self):
        return json.loads(self.repo.path(FLOW).read_text(encoding="utf-8"))

    def proposal(self, flow, reason="The run wants this change.", **extra):
        path = self.proposals / "proposal.json"
        path.write_text(json.dumps({"reason": reason, "flow": flow, **extra}), encoding="utf-8")
        return str(path)

    def propose(self, flow, want=0, **extra):
        return self.run_flow("propose", self.proposal(flow, **extra), want=want)

    def digest(self, out):
        found = re.search(r"(?m)^CHANGE (\w+) ([0-9a-f]{64})$", out)
        self.assertIsNotNone(found, out)
        return found[1], found[2]

    def with_steps(self, *steps):
        flow = self.flow_file()
        for step in steps:
            append(flow, copy.deepcopy(step))
        return flow

    def without_steps(self, *names):
        flow = self.flow_file()
        flow["steps"] = [step for step in flow["steps"] if step["id"] not in names]
        for step in flow["steps"]:
            for key in ("steps", "then"):
                inputs = step.get("inputs", {})
                if isinstance(inputs.get(key), list):
                    inputs[key] = [item for item in inputs[key] if item not in names]
        return flow

    def build(self):
        self.repo.resolve(TICKET)

    def pass_reviews(self, out):
        with tempfile.TemporaryDirectory() as tmp:
            reply = Path(tmp) / "reply.md"
            reply.write_text("REVIEW: PASS\n", encoding="utf-8")
            while out.startswith("REVIEW"):
                self.run_flow("verdict", str(reply))
                out = self.run_flow("next")
        return out

    def marks(self):
        path = self.repo.path(MARKS)
        return path.read_text(encoding="utf-8").splitlines() if path.exists() else []

    def progress(self):
        return read_progress(self.repo.state())

    def events(self):
        return self.repo.log()

    def edit_step(self, ident, inputs, want=0, **extra):
        path = self.proposals / "edit.json"
        path.write_text(json.dumps({"reason": "Focus the next review.", "edit": {"id": ident, "inputs": inputs},
                                    **extra}), encoding="utf-8")
        return self.run_flow("propose", str(path), want=want)

    def test_v3_edit_updates_the_next_prompt_only_after_exact_approval(self):
        for folder in ("agents", "guides"):
            shutil.copytree(ROOT / folder, self.repo.path(folder))
        original = mode_flow_v3("fix")
        self.start(original)
        self.assertTrue(self.run_flow("next").startswith("BUILD "))
        note = "Check the empty and Unicode cases together."
        out = self.edit_step("ticket-review", {"context": note})
        cls, digest = self.digest(out)
        self.assertEqual(cls, "looser")
        self.assertIn("APPROVAL " + digest, out)
        self.assertIn(note, out)
        self.assertEqual(self.repo.head(), self.initial)
        self.assertIn("waits", self.run_flow("next", want=1))
        self.assertIn("exact digest", self.run_flow("propose", "approval=" + "0"*64, want=1))
        self.run_flow("propose", "approval=" + digest)
        next(s for s in original["steps"] if s["id"] == "ticket-review")["inputs"]["context"] = note
        self.assertEqual(self.flow_file(), original)
        self.assertEqual(self.progress()["changes"][0]["outcome"], "approved")
        self.build()
        self.assertTrue(self.run_flow("next").startswith("REVIEW "))
        self.assertIn(note, self.run_flow("prompt"))

    def test_single_step_edit_can_be_previewed_and_discarded_from_the_cli(self):
        original = mode_flow_v3("fix")
        self.start(original)
        path = self.proposals / "edit.json"
        path.write_text(json.dumps({"reason": "Prepare the retry.", "edit": {
            "id": "build", "inputs": {"context": "Check the missing report."}}}), encoding="utf-8")
        result = self.blocks_cli("propose", "f", str(path))
        self.assertEqual(result.returncode, 0, result.stderr)
        cls, digest = self.digest(result.stdout)
        self.assertEqual(cls, "looser")
        self.assertIn("APPROVAL " + digest, result.stdout)
        answer = self.blocks_cli("propose", "f", "--discard", digest)
        self.assertEqual(answer.returncode, 0, answer.stderr)
        self.assertEqual(self.flow_file(), original)
        self.assertEqual(self.repo.head(), self.initial)
        self.assertEqual(self.repo.porcelain(), "")
        self.assertEqual(self.progress()["changes"][-1]["outcome"], "discarded")

    def test_v3_preapproved_read_only_consult_runs_between_build_and_review(self):
        from test_interpreter_agents import with_consult

        original = dict(mode_flow_v3("fix"), adopt="stricter")
        self.start(original, auto=True)
        self.assertTrue(self.run_flow("next").startswith("BUILD "))
        result = self.blocks_cli("propose", "f", self.proposal(with_consult(original)))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("ADOPTED stricter", result.stdout)
        self.assertEqual(self.progress()["changes"][0]["by"], "script")
        self.build()
        self.assertTrue(self.run_flow("next").startswith("ASK architect "))
        answer = self.proposals / "answer.md"
        answer.write_text("## Answer\n\nKeep it.\n\nANSWER: GIVEN\n", encoding="utf-8")
        self.run_flow("verdict", str(answer))
        self.assertTrue(self.run_flow("next").startswith("REVIEW "))
        self.assertEqual(self.events().count("BLOCK-STEP consult-before-review"), 1)

    def test_v3_changes_still_obey_the_floor_and_unattended_policy(self):
        flow = mode_flow_v3("fix")
        self.start(flow, auto=True)
        for ident, fields, expected in (("ticket-review", {"context": "Read this."}, "looser"),
                                        ("build", {"role": "ticket-reviewer"}, "forbidden")):
            out = self.edit_step(ident, fields, want=1)
            self.assertIn("REFUSED " + expected, out)
            self.assertEqual(self.flow_file(), flow)
            self.assertEqual(self.repo.head(), self.initial)
        self.assertEqual([row["outcome"] for row in self.progress()["changes"]], ["refused"] * 2)

    def test_malformed_single_step_edits_never_start_a_repair(self):
        flow = mode_flow_v3("fix")
        self.start(flow)
        for ident, fields, extra in (("unknown", {"context": "a"}, {}), ("build", {}, {}),
                                     ("build", ["a"], {}), ("build", {"context": "a"}, {"flow": flow}),
                                     ("build", {"context": "a"}, {"tickets": {}})):
            self.assertTrue(self.edit_step(ident, fields, 1, **extra).startswith("STOP"))
        self.assertEqual(self.progress()["changes"], [])
        self.assertEqual(self.repo.porcelain(), "")

    # ---- adopted ----------------------------------------------------------

    def test_a_stricter_proposal_is_adopted_and_the_ticket_in_progress_runs_the_check(self):
        self.start(self.base())
        self.assertTrue(self.run_flow("next").startswith("BUILD "))
        out = self.propose(self.with_steps(*routed()))
        cls, digest = self.digest(out)
        self.assertEqual(cls, "stricter")
        self.assertIn("+++ b/" + FLOW, out)
        self.assertRegex(out, r"(?m)^ADOPTED stricter %s$" % digest)
        head = self.repo.head()
        self.assertNotEqual(head, self.initial)
        self.assertEqual(self.repo.porcelain(), "")
        self.assertEqual(self.repo.git("diff", "--name-only", self.initial, head), FLOW)
        self.assertEqual(self.repo.git("log", "-1", "--format=%s"), "plan(f): adopt Block Flow change " + digest[:12])
        self.assertIn("BLOCK-CHANGE-STRICTER %s adopted" % digest[:12], self.events())
        data = self.progress()
        self.assertEqual(data["plan_revision"], head)
        change, = data["changes"]
        self.assertEqual((change["digest"], change["class"], change["outcome"], change["by"]),
                         (digest, "stricter", "adopted", "script"))
        self.assertEqual((change["old_revision"], change["new_revision"]), (self.initial, head))
        revision, = data["revisions"]
        self.assertEqual((revision["new_revision"], revision["change"], revision["added"]), (head, digest, []))
        self.build()
        out = self.run_flow("next")
        self.assertTrue(out.startswith("REVIEW "), out)
        self.assertEqual(self.marks(), ["compat"])
        self.pass_reviews(out)

    def test_an_adopted_change_applies_to_the_next_ticket_too(self):
        self.start(self.base())
        self.propose(self.with_steps(*routed()))
        self.assertTrue(self.run_flow("next").startswith("BUILD "))
        self.build()
        out = self.pass_reviews(self.run_flow("next"))
        self.assertTrue(out.startswith("BUILD "), out)
        self.repo.resolve("plans/f/tasks/02-b.md")
        self.pass_reviews(self.run_flow("next"))
        # Ticket 02 changed the tree. Its check still proves HEAD, but ticket 01 must be rechecked.
        rows = {r["ticket"]: r["attempts"] for r in self.progress()["checks"] if r.get("routed")}
        self.assertEqual(self.marks(), ["compat"] * 3)
        self.assertEqual({t: len(a) for t, a in rows.items()}, {"01": 2, "02": 1})
        self.assertTrue(all(a[-1]["head"] == self.repo.head() for a in rows.values()))

    def test_a_stricter_proposal_that_adds_a_scheduled_check_extends_the_evidence(self):
        self.start(self.base())
        step = {"id": "boundary-check", "type": "run_check", "version": 1, "inputs": {"check_id": "boundary"},
                "needs": ["tickets"], "reason": "Verify the boundary once the tickets are done."}
        flow = self.flow_file()
        next(item for item in flow["steps"] if item["id"] == "build-approved")["inputs"]["then"].append(step["id"])
        flow["steps"].append(step)
        out = self.propose(flow)
        self.assertRegex(out, r"(?m)^ADOPTED stricter [0-9a-f]{64}$")
        data = self.progress()
        self.assertEqual([row["id"] for row in data["checks"]], ["boundary-check"])
        self.assertEqual(data["revisions"][0]["added"], ["boundary-check"])
        self.assertEqual(data["checks"][0]["added_in"], self.repo.head())

    # ---- waiting ------------------------------------------------------------

    def waiting(self, **kwargs):
        self.start(self.base(adopt=False), **kwargs)
        out = self.propose(self.with_steps(*routed()))
        cls, digest = self.digest(out)
        self.assertEqual(cls, "stricter")
        self.assertRegex(out, r"(?m)^APPROVAL %s$" % digest)
        self.assertNotIn("ADOPTED", out)
        return digest

    def test_without_adopt_the_change_waits_and_next_stops_until_the_yes(self):
        digest = self.waiting()
        self.assertEqual(self.repo.head(), self.initial)
        self.assertEqual(self.repo.porcelain(), "M " + FLOW)
        self.assertEqual(self.repo.git("diff", "--cached", "--name-only"), "")
        self.assertIn("BLOCK-CHANGE-STRICTER %s pending" % digest[:12], self.events())
        self.assertEqual(self.progress()["changes"][0]["outcome"], "pending")
        stop = self.run_flow("next", want=1)
        self.assertEqual(stop, "STOP a Block Flow change %s (stricter) waits for the user's yes: feature-flow blocks "
                               "propose f --approve %s or --discard %s" % (digest[:12], digest, digest))
        second = self.run_flow("propose", self.proposal(self.with_steps(*routed("boundary"))), want=1)
        self.assertEqual(second, "STOP a Block Flow change %s is already waiting" % digest[:12])
        self.assertEqual(self.repo.head(), self.initial)

        for action in ("approval=", "discard="):
            wrong = self.run_flow("propose", action + "0" * 64, want=1)
            self.assertTrue(wrong.startswith("STOP"), wrong)
        self.assertEqual(self.repo.head(), self.initial)
        self.assertEqual(self.repo.porcelain(), "M " + FLOW)
        self.assertEqual(self.progress()["changes"][0]["outcome"], "pending")

        out = self.run_flow("propose", "approval=" + digest)
        self.assertIn("COMMITTED Block Flow change %s" % digest, out)
        head = self.repo.head()
        self.assertNotEqual(head, self.initial)
        self.assertEqual(self.repo.porcelain(), "")
        self.assertIn("BLOCK-CHANGE-STRICTER %s approved" % digest[:12], self.events())
        change, = self.progress()["changes"]
        self.assertEqual((change["outcome"], change["by"], change["new_revision"]), ("approved", "user", head))
        self.assertTrue(self.run_flow("next").startswith("BUILD "))
        self.build()
        self.assertTrue(self.run_flow("next").startswith("REVIEW "))
        self.assertEqual(self.marks(), ["compat"])

    def test_a_waiting_change_cannot_be_approved_twice_or_after_the_draft_changed(self):
        digest = self.waiting()
        path = self.repo.path(FLOW)
        reviewed = path.read_bytes()
        path.write_bytes(reviewed + b"\n")
        stale = self.run_flow("propose", "approval=" + digest, want=1)
        self.assertTrue(stale.startswith("STOP"), stale)
        self.assertEqual(self.repo.head(), self.initial)
        path.write_bytes(reviewed)
        self.run_flow("propose", "approval=" + digest)
        again = self.run_flow("propose", "approval=" + digest, want=1)
        self.assertTrue(again.startswith("STOP"), again)

    def test_discard_restores_the_files_and_the_run_goes_on(self):
        before = self.base(adopt=False)
        digest = self.waiting()
        out = self.run_flow("propose", "discard=" + digest)
        self.assertIn("DISCARDED Block Flow change %s" % digest, out)
        self.assertEqual(self.repo.head(), self.initial)
        self.assertEqual(self.repo.porcelain(), "")
        self.assertEqual(self.flow_file(), before)
        self.assertIn("BLOCK-CHANGE-STRICTER %s discarded" % digest[:12], self.events())
        self.assertEqual(self.progress()["changes"][0]["outcome"], "discarded")
        self.assertTrue(self.run_flow("next").startswith("BUILD "))

    def test_a_looser_change_waits_without_auto(self):
        self.start(self.base(*routed()))
        out = self.propose(self.without_steps("compat-when", "compat-check"))
        cls, digest = self.digest(out)
        self.assertEqual(cls, "looser")
        self.assertRegex(out, r"(?m)^APPROVAL %s$" % digest)
        stop = self.run_flow("next", want=1)
        self.assertIn("(looser) waits for the user's yes", stop)

    # ---- refused ------------------------------------------------------------

    def refused(self, flow, cls, **extra):
        head = self.repo.head()
        before = self.flow_file()
        out = self.propose(flow, want=1, **extra)
        found = re.search(r"(?m)^REFUSED %s ([0-9a-f]{64}): \S" % cls, out)
        self.assertIsNotNone(found, out)
        self.assertEqual(self.repo.head(), head)
        self.assertEqual(self.repo.porcelain(), "")
        self.assertEqual(self.flow_file(), before)
        self.assertIn("BLOCK-CHANGE-%s %s refused" % (cls.upper(), found[1][:12]), self.events())
        self.assertEqual(self.progress()["changes"][-1]["outcome"], "refused")
        return found[1]

    def test_under_auto_a_looser_change_is_refused_and_the_run_goes_on(self):
        self.start(self.base(*routed()), auto=True)
        self.refused(self.without_steps("compat-when", "compat-check"), "looser")
        self.assertTrue(self.run_flow("next").startswith("BUILD "))
        self.build()
        self.assertTrue(self.run_flow("next").startswith("REVIEW "))
        self.assertEqual(self.marks(), ["compat"])

    def test_under_auto_a_stricter_change_without_adopt_is_refused(self):
        self.start(self.base(adopt=False), auto=True)
        self.refused(self.with_steps(*routed()), "stricter")
        self.assertTrue(self.run_flow("next").startswith("BUILD "))

    def test_a_forbidden_change_is_refused_in_every_mode(self):
        command = {"id": "shell-step", "type": "command", "version": 1, "at": "after_build",
                   "inputs": {"shell": "echo hi", "timeout_seconds": 1}, "reason": "A shell line."}

        def edited(flow):
            next(item for item in flow["steps"] if item["id"] == "build")["reason"] += " Changed mid-run."
            return flow

        cases = {
            "command step": lambda flow: append(flow, command),
            "template step edited": edited,
            "unregistered check": lambda flow: self.append_all(flow, routed("nope")),
            "version 1 flow": lambda flow: dict(flow, version=1),
        }
        for auto in (False, True):
            for name, make in cases.items():
                with self.subTest(case=name, auto=auto):
                    self.setUp()
                    self.start(self.base(), auto=auto)
                    self.refused(make(self.flow_file()), "forbidden")
                    self.assertTrue(self.run_flow("next").startswith("BUILD "))

    def test_a_flow_that_fails_validation_is_refused_with_its_first_problem(self):
        self.start(self.base())
        flow = self.flow_file()
        flow["steps"].append({"id": "broken", "type": "nonsense", "version": 1, "inputs": {}, "reason": "x"})
        digest = self.refused(flow, "forbidden")
        self.assertRegex(self.run_flow("next"), r"^BUILD ")
        self.assertEqual(len(self.progress()["changes"]), 1)
        self.assertEqual(self.progress()["changes"][0]["digest"], digest)

    # ---- the proposal file and the preconditions ----------------------------------

    def test_a_proposal_whose_tickets_are_not_text_by_file_name_stops(self):
        self.start(self.base())
        out = self.propose(self.with_steps(*routed()), want=1, tickets={"03-c.md": 3})
        self.assertEqual(out, "STOP the proposal's tickets must map new ticket file names to their text")
        self.assertEqual(self.repo.head(), self.initial)

    def test_a_bad_proposal_file_stops_and_changes_nothing(self):
        self.start(self.base())
        flow = json.dumps(self.with_steps(*routed()))
        cases = {
            "missing": str(self.proposals / "nothing.json"),
            "not json": None,
            "duplicate key": '{"reason": "a", "reason": "b", "flow": %s}' % flow,
            "constant": '{"reason": "a", "flow": %s, "x": NaN}' % flow,
            "no reason": '{"flow": %s}' % flow,
            "two lines": json.dumps({"reason": "a\nb", "flow": json.loads(flow)}),
            "flow not an object": '{"reason": "a", "flow": []}',
            "too large": '{"reason": "a", "flow": %s, "pad": "%s"}' % (flow, "x" * (256 * 1024)),
        }
        for name, text in cases.items():
            with self.subTest(case=name):
                path = text
                if text is None or not text.startswith(str(self.proposals)):
                    path = str(self.proposals / "bad.json")
                    Path(path).write_text("{" if text is None else text, encoding="utf-8")
                out = self.run_flow("propose", path, want=1)
                self.assertTrue(out.startswith("STOP"), out)
                self.assertEqual(self.repo.head(), self.initial)
                self.assertEqual(self.repo.porcelain(), "")
                self.assertEqual(self.progress()["changes"], [])

    def test_a_proposal_that_changes_nothing_stops(self):
        self.start(self.base())
        out = self.propose(self.flow_file(), want=1)
        self.assertTrue(out.startswith("STOP"), out)
        self.assertEqual(self.progress()["changes"], [])

    def test_a_proposal_needs_the_owner_and_a_version_2_run(self):
        self.start(self.base())
        self.token = "wrong"
        out = self.run_flow("propose", self.proposal(self.with_steps(*routed())), want=1)
        self.assertTrue(out.startswith("STOP"), out)
        self.assertEqual(self.repo.head(), self.initial)

    def test_a_version_1_run_cannot_propose(self):
        flow = mode_flow("fix")
        self.start(flow)
        out = self.propose(self.base(), want=1)
        self.assertTrue(out.startswith("STOP"), out)
        self.assertEqual(self.repo.head(), self.initial)

    def test_add_check_is_refused_while_a_change_waits(self):
        self.waiting()
        out = self.blocks_cli("add-check", "f", "boundary", "--after", "tickets", "--reason", "More.")
        self.assertNotEqual(out.returncode, 0, out.stdout)
        self.assertEqual(self.repo.head(), self.initial)

    def test_the_command_is_runner_only(self):
        self.start(self.base())
        result = subprocess.run([sys.executable, "scripts/flow.py", "f", "propose", "x.json"], cwd=self.repo.dir,
                                env=self.env(), text=True, capture_output=True, timeout=90)
        self.assertEqual(result.returncode, 1)
        self.assertIn("STOP run the conductor through scripts/flow-trust.py", result.stdout)

    # ---- the CLI ------------------------------------------------------------

    def test_the_blocks_propose_cli_previews_approves_and_discards_by_digest(self):
        self.start(self.base(adopt=False))
        path = self.proposal(self.with_steps(*routed()))
        preview = self.blocks_cli("propose", "f", path)
        self.assertEqual(preview.returncode, 0, preview.stdout + preview.stderr)
        found = re.search(r"(?m)^APPROVAL ([0-9a-f]{64})$", preview.stdout)
        self.assertIsNotNone(found, preview.stdout)
        digest = found[1]
        self.assertEqual(self.repo.head(), self.initial)
        discard = self.blocks_cli("propose", "f", "--discard", digest)
        self.assertEqual(discard.returncode, 0, discard.stdout + discard.stderr)
        self.assertIn("DISCARDED Block Flow change %s" % digest, discard.stdout)
        self.assertEqual(self.repo.porcelain(), "")
        again = self.blocks_cli("propose", "f", path)
        digest = re.search(r"(?m)^APPROVAL ([0-9a-f]{64})$", again.stdout)[1]
        approve = self.blocks_cli("propose", "f", "--approve", digest)
        self.assertEqual(approve.returncode, 0, approve.stdout + approve.stderr)
        self.assertIn("COMMITTED Block Flow change %s" % digest, approve.stdout)
        self.assertNotEqual(self.repo.head(), self.initial)

    def test_the_blocks_propose_cli_checks_its_arguments_and_session(self):
        self.start(self.base())
        path = self.proposal(self.with_steps(*routed()))
        bad_feature = self.blocks_cli("propose", "../f", path)
        self.assertEqual(bad_feature.returncode, 2, bad_feature.stdout)
        bad_digest = self.blocks_cli("propose", "f", "--approve", "abc")
        self.assertEqual(bad_digest.returncode, 2, bad_digest.stdout)
        both = self.blocks_cli("propose", "f", path, "--approve", "0" * 64)
        self.assertEqual(both.returncode, 2, both.stdout)
        self.token = None
        no_session = self.blocks_cli("propose", "f", path)
        self.assertEqual(no_session.returncode, 2, no_session.stdout)
        self.assertEqual(self.repo.head(), self.initial)


if __name__ == "__main__":
    unittest.main()
