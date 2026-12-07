"""Drive the opt-in flow through the existing trusted runner and repository."""

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from helpers import ROOT, Repo

sys.path.insert(0, str(ROOT))

from feature_flow.infra.block_evidence import read_progress
from feature_flow.plan.block_modes import mode_flow

FLOW = "plans/f/flow.json"
COMMANDS = "plans/f/commands.md"
TICKET = "plans/f/tasks/01-a.md"
STATE = ".feature-flow/state/flow-f.state"
MARKS = ".feature-flow/state/ran"


def extra(name, command, *, reason=None, ticket=None):
    inputs = {"check_id": command}
    if ticket is not None:
        inputs["ticket"] = ticket
    return {
        "id": name, "type": "run_check", "version": 1, "inputs": inputs,
        "needs": ["build" if ticket else "tickets"], "reason": reason or "Verify the approved compatibility behavior.",
    }


@unittest.skipUnless(importlib.util.find_spec("jsonschema"), "requires the optional blocks extra")
class BlockExecution(unittest.TestCase):
    def setUp(self):
        self.repo = Repo(tickets=(("01-a", "Check compatibility", "—"),))
        self.addCleanup(self.repo.close)
        self.token = None
        self.trust = "new"
        self.homes = {}
        self.environment = {}
        for name in ("CLAUDE_HOME", "AGENTS_HOME", "FEATURE_FLOW_HOME"):
            directory = tempfile.TemporaryDirectory()
            self.addCleanup(directory.cleanup)
            self.homes[name] = directory.name
        shutil.copy(ROOT / "scripts" / "flow-trust.py", self.repo.path("scripts"))
        self.repo.set_status(TICKET, "resolved")
        self.repo.path(COMMANDS).write_text(
            "# Commands\n\nMode: fix\nBlock check compat: `\"%s\" verify_feature.py compat`\n"
            "Block check boundary: `\"%s\" verify_feature.py boundary`\n" % (sys.executable, sys.executable),
            encoding="utf-8",
        )
        self.repo.path("verify_feature.py").write_text(
            "import os\n"
            "import sys\n"
            "from pathlib import Path\n"
            "import time\n"
            "assert 'FLOW_TRUST' not in os.environ and 'FLOW_SESSION' not in os.environ\n"
            "state = Path('.feature-flow/state')\n"
            "if state.is_dir():\n"
            "    with (state / 'ran').open('a') as history:\n"
            "        print(sys.argv[1], file=history)\n"
            "if (state / 'interrupt').exists():\n"
            "    (state / 'running').touch()\n"
            "    deadline = time.monotonic() + 60\n"
            "    while not (state / 'release').exists() and time.monotonic() < deadline:\n"
            "        time.sleep(0.02)\n"
            "    (state / 'idle').touch()\n"
            "print('stdout from ' + sys.argv[1])\n"
            "print(str(Path.cwd()), file=sys.stderr)\n"
            "sys.exit(int(Path('failure').exists()))\n",
            encoding="utf-8",
        )
        self.repo.commit("approve named verification bindings")

    def env(self):
        env = {key: value for key, value in os.environ.items() if not key.startswith("FLOW_")}
        env.update(self.homes, FLOW_TRUST=self.trust)
        env.update(self.environment)
        if self.token:
            env["FLOW_SESSION"] = self.token
        return env

    def run_flow(self, *args, want=0, trusted=True):
        file = "scripts/flow-trust.py" if trusted else "scripts/flow.py"
        result = subprocess.run(
            [sys.executable, "-I", file, "f", *args], cwd=self.repo.dir, env=self.env(),
            text=True, capture_output=True, timeout=90,
        )
        self.assertEqual(result.returncode, want, (result.stdout, result.stderr))
        lines = result.stdout.splitlines()
        if trusted and lines[0].startswith("TRUST "):
            self.trust = lines.pop(0).split()[1]
        return "\n".join(lines)

    def start(self):
        output = self.run_flow("start")
        self.assertTrue(output.startswith("OK "), output)
        self.token = output.split()[1]

    def write_flow(self, *additional, flow=None, commit=True):
        flow = flow or mode_flow("fix")
        indexed = {step["id"]: step for step in flow["steps"]}
        for step in additional:
            container, key = ("tickets", "steps") if "ticket" in step["inputs"] else ("build-approved", "then")
            indexed[container]["inputs"][key].append(step["id"])
            flow["steps"].append(step)
        self.repo.path(FLOW).write_text(json.dumps(flow, indent=2) + "\n", encoding="utf-8")
        if commit:
            self.repo.commit("plan(f): approve flow")

    def marks(self):
        path = self.repo.path(MARKS)
        return path.read_text(encoding="utf-8").splitlines() if path.exists() else []

    def progress(self):
        return read_progress(self.repo.state())

    def test_specialist_handoffs_and_judged_evidence_through_trusted_runner(self):
        from feature_flow.plan.block_progress import collect
        for folder in ("agents", "guides"):
            shutil.copytree(ROOT / folder, self.repo.path(folder), dirs_exist_ok=True)
        self.repo.set_status(TICKET, "open")
        ticket = self.repo.path(TICKET)
        ticket.write_text(ticket.read_text(encoding="utf-8").replace("Status: open",
                          "Status: open\nBuilder: frontend\nReviewer: security"), encoding="utf-8")
        self.write_flow(extra("compat-check", "compat"))
        self.start()
        self.assertIn("BUILD ", self.run_flow("next"))
        self.assertIn("Specialty focus: frontend", self.run_flow("prompt"))
        self.repo.resolve(TICKET)
        built = self.repo.head()
        self.assertIn("REVIEW ", self.run_flow("next"))
        self.assertIn("Specialty focus: security", self.run_flow("prompt"))
        with tempfile.TemporaryDirectory() as tmp:
            reply = Path(tmp) / "reply.md"
            reply.write_text("REVIEW: PASS\n", encoding="utf-8")
            self.run_flow("verdict", str(reply))
            self.assertIn("REVIEW", self.run_flow("next"))
            self.assertIn("Specialty focus: security", self.run_flow("prompt"))
            self.run_flow("verdict", str(reply))
            self.assertIn("DONE", self.run_flow("next"))
        progress = collect(self.repo.dir, "f")
        self.assertEqual(progress["state_integrity"], "matched_runner_manifest")
        builder, spec, quality = progress["specialty_handoffs"]
        self.assertEqual([row["phase"] for row in (builder, spec, quality)], ["build", "review", "review-quality"])
        self.assertEqual([row["outcome"]["status"] for row in (builder, spec, quality)], ["verified", "pass", "pass"])
        self.assertEqual(builder["outcome"]["revision"], built)
        self.assertEqual(progress["checks"][0]["status"], "passed")

    def test_feature_check_and_real_repair_reuse_prior_success(self):
        compat = extra("compatibility", "compat")
        boundary = extra("boundary-check", "boundary", reason="Verify the documented version boundary.")
        self.write_flow(compat)
        initial = self.repo.head()
        self.start()
        self.assertEqual(self.progress()["checks"][0]["status"], "pending")
        self.assertIn("DONE f", self.run_flow("next"))
        self.assertEqual(self.marks(), ["compat"])
        first_receipt = self.progress()["checks"][0]["attempts"][0]
        self.assertEqual(first_receipt["status"], "passed")
        self.assertEqual(first_receipt["plan_revision"], initial)
        self.assertEqual(first_receipt["evidence"]["checkout"], self.repo.dir.resolve().as_posix())
        self.assertIn("stdout from compat", first_receipt["evidence"]["output"])

        self.start()
        self.assertIn("Add in-scope", self.run_flow("replan-prompt", "repair"))
        self.write_flow(compat, boundary, commit=False)
        self.assertIn("Add boundary-check (boundary)", self.run_flow("repair-check"))
        self.repo.commit("plan(f): approve the added boundary check")
        revised = self.repo.head()
        self.assertIn("DONE f", self.run_flow("next"))
        data = self.progress()
        self.assertEqual(self.marks(), ["compat", "boundary"])
        self.assertEqual(data["checks"][0]["attempts"], [first_receipt])
        self.assertEqual(data["checks"][1]["attempts"][0]["sequence"], 3)
        self.assertEqual(data["revisions"], [{
            "sequence": 2, "old_revision": initial, "new_revision": revised, "reason": boundary["reason"],
            "added": ["boundary-check"],
        }])

    def test_failed_check_stops_and_retains_original_attempt_after_fix(self):
        self.repo.path("failure").write_text("emulate the regression\n", encoding="utf-8")
        self.write_flow(extra("compatibility", "compat"))
        self.start()
        self.assertIn("Block Flow check compatibility failed", self.run_flow("next", want=1))
        self.assertIn("Block Flow check compatibility failed", self.run_flow("next", want=1))
        self.assertEqual(self.marks(), ["compat"])
        first = self.progress()["checks"][0]["attempts"][0]
        self.assertEqual(first["evidence"]["exit_code"], 1)
        self.repo.path("failure").unlink()
        self.repo.commit("fix: restore compatibility")
        self.assertIn("DONE f", self.run_flow("next"))
        attempts = self.progress()["checks"][0]["attempts"]
        self.assertEqual(attempts[0], first)
        self.assertEqual(attempts[1]["status"], "passed")
        self.assertEqual(self.marks(), ["compat", "compat"])

    def test_raw_side_effect_step_and_template_changes_block_start(self):
        changed = mode_flow("fix")
        changed["steps"][-1]["reason"] = "replace required behavior"
        self.write_flow(flow=changed)
        self.assertIn("keep the built-in", self.run_flow("start", want=1))
        self.write_flow({
            "type": "command", "id": "arbitrary", "version": 1,
            "inputs": {"shell": "printf unapproved", "timeout_seconds": 60},
            "needs": ["tickets"], "reason": "Try a different command.",
        })
        self.assertIn("unsupported Block Flow step", self.run_flow("start", want=1))
        self.assertEqual(self.marks(), [])

    def test_unapproved_revision_and_tampered_evidence_stop(self):
        compat = extra("compatibility", "compat")
        self.write_flow(compat)
        self.start()
        self.write_flow(compat, extra("boundary-check", "boundary"))
        self.assertIn("pinned", self.run_flow("next", want=1))
        self.assertEqual(self.marks(), [])
        self.repo.git("reset", "--hard", "HEAD^")
        self.assertIn("DONE f", self.run_flow("next"))
        saved = self.repo.path(STATE)
        saved.write_text(saved.read_text(encoding="utf-8").replace("stdout from compat", "forged success"),
                         encoding="utf-8")
        result = self.run_flow("next", want=1)
        self.assertIn("flow-f.state", result)
        self.assertEqual(self.marks(), ["compat"])

    def test_repair_preview_pins_the_exact_addition(self):
        compat = extra("compatibility", "compat")
        self.write_flow(compat)
        self.start()
        self.run_flow("replan-prompt", "repair")
        self.write_flow(extra("boundary-check", "boundary"), commit=False)
        self.assertIn("retain every existing check", self.run_flow("repair-check", want=1))
        self.write_flow(compat, extra("boundary-check", "boundary"), commit=False)
        self.run_flow("repair-check")
        self.write_flow(compat, extra("boundary-check", "boundary", reason="Changed since the preview."))
        self.assertIn("exact flow.json", self.run_flow("next", want=1))
        self.assertEqual(self.marks(), [])
        self.run_flow("repair-check")
        self.assertIn("DONE f", self.run_flow("next"))

    def test_repair_adds_specific_ticket_check_before_review_without_rebuilding(self):
        self.repo.set_status(TICKET, "open")
        commands = self.repo.path(COMMANDS)
        with commands.open("a", encoding="utf-8") as file:
            file.write('Build: `"%s" -c "pass"`\nTest: `"%s" -c "pass"`\n' % (sys.executable, sys.executable))
        self.write_flow()
        self.start()
        self.assertIn("BUILD %s 01" % TICKET, self.run_flow("next"))
        self.repo.resolve(TICKET)
        built = self.repo.head()
        self.run_flow("replan-prompt", "repair")
        self.write_flow(extra("ticket-compat", "compat", ticket="01"), commit=False)
        self.assertIn("Add ticket-compat", self.run_flow("repair-check"))
        self.repo.commit("plan(f): add the check needed for ticket 01")
        self.assertIn("REVIEW %s 01" % TICKET, self.run_flow("next"))
        self.assertEqual(self.marks(), ["compat"])
        self.assertEqual(self.repo.state()["base"], self.repo.git("rev-parse", built + "^"))
        data = self.progress()
        check = data["checks"][0]
        self.assertEqual((check["boundary"], check["ticket"], check["status"]), ("ticket", "01", "passed"))
        self.assertEqual(check["attempts"][0]["head"], self.repo.head())

    def test_ticket_check_runs_in_its_lane_checkout(self):
        self.environment["FLOW_LANES"] = "2"
        self.repo.set_status(TICKET, "open")
        self.write_flow(extra("lane-compat", "compat", ticket="01"))
        self.start()
        handoff = self.run_flow("next")
        self.assertIn("BUILD %s 01" % TICKET, handoff)
        lane = self.repo.path(".feature-flow/lanes/f/lane-1")
        ticket = lane / TICKET
        ticket.write_text(ticket.read_text(encoding="utf-8").replace("Status: open", "Status: resolved"),
                          encoding="utf-8")
        (lane / "build.txt").write_text("done\n", encoding="utf-8")
        subprocess.run(["git", "add", "-A"], cwd=lane, check=True)
        subprocess.run(["git", "commit", "-qm", "build in the lane"], cwd=lane, check=True)
        self.assertIn("REVIEW %s 01" % TICKET, self.run_flow("next", "1"))
        receipt = self.progress()["checks"][0]["evidence"]
        self.assertIn(lane.resolve().as_posix(), receipt["output"])
        self.assertEqual(receipt["checkout"], lane.resolve().as_posix())

    def test_explicit_takeover_recovers_interrupted_intent(self):
        self.write_flow(extra("compatibility", "compat"))
        self.start()
        folder = self.repo.path(".feature-flow/state")
        (folder / "interrupt").touch()
        env = dict(self.env(), FLOW_TRUSTED="1")
        with subprocess.Popen([sys.executable, "-I", "scripts/flow.py", "f", "next"], cwd=self.repo.dir,
                              env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as conductor:
            try:
                self.wait_for(folder / "running")
                self.assertEqual(self.progress()["checks"][0]["status"], "running")
                self.trust = "new"
                self.environment["FLOW_TAKEOVER"] = "1"
                result = self.run_flow("start", want=1)
                self.assertIn("another conductor command", result)
            finally:
                if conductor.poll() is None:
                    conductor.kill()
                (folder / "release").touch()
        self.wait_for(folder / "idle")
        (folder / "interrupt").unlink()
        self.trust = "new"
        self.start()
        self.assertIn("DONE f", self.run_flow("next"))
        attempts = self.progress()["checks"][0]["attempts"]
        self.assertEqual([row["status"] for row in attempts], ["interrupted", "passed"])
        self.assertIsNone(attempts[0]["evidence"])
        self.assertEqual(self.marks(), ["compat", "compat"])

    def test_takeover_restores_historical_checkout_before_pin_check(self):
        earlier = self.repo.head()
        self.write_flow(extra("compatibility", "compat"))
        approved = self.repo.head()
        home = self.repo.git("symbolic-ref", "--short", "HEAD")
        self.start()
        # A test-first proof saves its restore target before detaching to the failing test commit.
        with self.repo.path(STATE).open("a", encoding="utf-8") as handle:
            handle.write("restore=%s\n" % home)
        self.repo.git("checkout", "-q", "--detach", earlier)
        self.trust = "new"
        self.environment["FLOW_TAKEOVER"] = "1"
        self.start()
        self.assertEqual(self.repo.head(), approved)
        self.assertFalse(self.repo.state().get("restore"))
        self.assertIn("DONE f", self.run_flow("next"))

    def wait_for(self, path):
        deadline = time.monotonic() + 15
        while not path.exists() and time.monotonic() < deadline:
            time.sleep(0.02)
        self.assertTrue(path.exists(), str(path))

    def test_absent_flow_uses_legacy_conductor(self):
        self.start()
        self.assertIsNone(self.progress())
        self.assertIn("DONE f", self.run_flow("next"))
        self.assertEqual(self.marks(), [])

    def test_uncommitted_flow_and_unguarded_start_are_rejected(self):
        self.write_flow(extra("compatibility", "compat"), commit=False)
        self.assertIn("must match the committed plan", self.run_flow("start", want=1))
        self.repo.commit("plan(f): approve flow")
        self.assertIn("scripts/flow-trust.py", self.run_flow("start", want=1, trusted=False))
        self.assertEqual(self.marks(), [])
