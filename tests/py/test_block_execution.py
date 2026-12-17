"""Drive the opt-in flow through the existing trusted runner and repository."""

import importlib.util
import json
import os
import re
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

    def test_the_repair_prompt_holds_the_do_and_dont_section_once_and_runs_nothing(self):
        import test_contract_prompts
        self.write_flow()
        self.start()
        text = self.run_flow("replan-prompt", "repair")
        self.assertTrue(text.startswith("Add in-scope named verification"), text[:80])
        test_contract_prompts.Case().check(text, "planner")
        for imperative in ("Run repair-check.", "Then run next.", "Commit the exact checked flow.json"):
            self.assertNotIn(imperative, text)
        self.assertRegex(text, r"(?is)session[^.]*repair-check")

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

    def test_v3_named_check_is_scheduled_and_blocks_completion(self):
        from feature_flow.plan.block_modes_v3 import mode_flow_v3

        self.repo.path("failure").write_text("regression\n", encoding="utf-8")
        self.write_flow(extra("compatibility", "compat"), flow=mode_flow_v3("fix"))
        self.start()
        self.assertIn("Block Flow check compatibility failed", self.run_flow("next", want=1))
        self.assertEqual(self.marks(), ["compat"])
        self.assertEqual(self.progress()["checks"][0]["status"], "failed")

    def test_v3_ticket_verification_uses_validated_dependencies(self):
        from feature_flow.plan.block_modes_v3 import mode_flow_v3

        check = extra("ticket-proof", "compat", ticket="01")
        check["needs"] = ["test-first"]
        self.write_flow(check, flow=mode_flow_v3("fix"))
        self.start()
        self.assertIn("DONE f", self.run_flow("next"))
        self.assertEqual(self.marks(), ["compat"])

    def test_completed_ticket_check_is_invalidated_by_runtime_drift(self):
        self.repo.path("verify_feature.py").write_text(
            'import os\nassert not os.getenv("CHANGED_RUNTIME")\n', encoding="utf-8")
        self.write_flow(extra("ticket-proof", "compat", ticket="01"))
        self.start()
        self.assertIn("DONE f", self.run_flow("next"))
        self.environment["CHANGED_RUNTIME"] = "1"
        self.assertIn("Block Flow check ticket-proof failed", self.run_flow("next", want=1))
        attempts = self.progress()["checks"][0]["attempts"]
        self.assertEqual([a["status"] for a in attempts], ["passed", "failed"])

    def test_zero_execution_cannot_pass_named_verification(self):
        self.repo.path("verify_feature.py").write_text(
            'print("Ran 0 tests in 0.01s")\nprint("OK")\n', encoding="utf-8")
        self.write_flow(extra("compatibility", "compat"))
        self.start()
        self.assertIn("Block Flow check compatibility failed", self.run_flow("next", want=1))
        evidence = self.progress()["checks"][0]["evidence"]
        self.assertEqual(evidence["exit_code"], 0)
        self.assertIn("no checks executed", evidence["inconclusive"])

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

    def blocks_cli(self, *args, session=True, input_text=None, pythonpath=(ROOT,)):
        env = self.env()
        env.update(PYTHONPATH=os.pathsep.join(map(str, pythonpath)), PYTHONDONTWRITEBYTECODE="1")
        if not session:
            env.pop("FLOW_SESSION", None)
            env.pop("FLOW_TRUST", None)
        result = subprocess.run(
            [sys.executable, "-m", "feature_flow", "blocks", *args],
            cwd=self.repo.dir, env=env, text=True, input=input_text, capture_output=True, timeout=90,
        )
        if session:
            for line in result.stdout.splitlines():
                token = re.search(r"\bTRUST ([0-9a-f]{16}\.[0-9a-f]{16})$", line)
                if token:
                    self.trust = token[1]
        return result

    def add_check(self, check_id="boundary", *options, session=True):
        return self.blocks_cli("add-check", "f", check_id, "--after", "tickets", *options, session=session)

    def preview_digest(self, preview):
        self.assertEqual(preview.returncode, 0, preview.stdout + preview.stderr)
        approval = re.search(r"^APPROVAL ([0-9a-f]{64})$", preview.stdout, re.MULTILINE)
        self.assertIsNotNone(approval, preview.stdout)
        return approval[1]

    def repair_files(self):
        paths = (FLOW, COMMANDS, "plans/f/spec.md", TICKET, STATE, ".feature-flow/state/flow-f.trust")
        return {path: self.repo.path(path).read_bytes() for path in paths}

    def test_add_check_waits_for_the_approved_commit_and_preserves_evidence(self):
        self.write_flow(extra("compatibility", "compat"))
        self.start()
        self.assertIn("DONE f", self.run_flow("next"))
        saved = self.progress()["checks"][0]
        self.start()
        initial = self.repo.head()
        old = self.repair_files()
        reason = "Verify exports across the documented version boundary."

        draft = self.add_check("boundary", "--reason", reason)
        approval = self.preview_digest(draft)
        self.assertIn("boundary", draft.stdout)
        self.assertIn(reason, draft.stdout)
        self.assertIn(FLOW, draft.stdout)
        self.assertIn("--approve", draft.stdout)
        self.assertEqual(self.repo.head(), initial)
        self.assertEqual(self.repo.porcelain(), "M " + FLOW)
        self.assertEqual(self.repo.git("diff", "--cached", "--name-only"), "")
        self.assertEqual(self.marks(), ["compat"])
        paths = self.repair_files()
        for path in (COMMANDS, "plans/f/spec.md", TICKET):
            self.assertEqual(paths[path], old[path], path)
        progress = self.blocks_cli("progress", "f")
        self.assertEqual(progress.returncode, 0, progress.stderr)
        data = json.loads(progress.stdout)
        self.assertEqual(data["state_integrity"], "matched_runner_manifest")
        self.assertEqual(data["checks"], [saved])

        duplicate = self.add_check("boundary", "--reason", reason)
        self.assertEqual(duplicate.returncode, 0, duplicate.stdout + duplicate.stderr)
        self.assertEqual(self.repair_files(), paths)
        data = json.loads(paths[FLOW])
        steps = {step["id"]: step for step in data["steps"]}
        additions = [step for step in data["steps"] if step.get("inputs", {}).get("check_id") == "boundary"]
        self.assertEqual(len(additions), 1)
        added = additions[0]
        self.assertEqual(added["needs"], ["tickets"])
        self.assertIn(added["id"], steps["build-approved"]["inputs"]["then"])

        self.run_flow("next", want=1)
        self.assertEqual(self.marks(), ["compat"])
        self.assertEqual(self.repo.head(), initial)
        wrong = self.add_check("boundary", "--approve", "0" * 64)
        self.assertNotEqual(wrong.returncode, 0, wrong.stdout)
        self.assertEqual(self.repo.head(), initial)
        self.assertEqual(self.repair_files(), paths)
        self.assertEqual(self.marks(), ["compat"])

        flow_path = self.repo.path(FLOW)
        flow_path.write_bytes(paths[FLOW] + b"\n")
        stale = self.add_check("boundary", "--approve", approval)
        self.assertNotEqual(stale.returncode, 0, stale.stdout)
        self.assertEqual(self.repo.head(), initial)
        self.assertEqual(self.marks(), ["compat"])
        self.assertEqual(flow_path.read_bytes(), paths[FLOW] + b"\n")
        flow_path.write_bytes(paths[FLOW])

        accept = self.add_check("boundary", "--approve", approval)
        self.assertEqual(accept.returncode, 0, accept.stdout + accept.stderr)
        self.assertIn("DONE f", accept.stdout)
        approved = self.repo.head()
        self.assertNotEqual(approved, initial)
        self.assertEqual(self.repo.git("diff", "--name-only", initial, approved), FLOW)
        self.assertEqual(self.repo.porcelain(), "")
        self.assertEqual(self.marks(), ["compat", "compat", "boundary"])
        data = self.progress()
        self.assertEqual(data["checks"][0]["id"], saved["id"])
        self.assertEqual(data["checks"][0]["evidence"]["head"], approved)
        self.assertEqual(data["checks"][1]["status"], "passed")
        self.assertEqual(data["checks"][1]["evidence"]["head"], approved)
        self.assertEqual(data["revisions"], [{
            "sequence": 2, "old_revision": initial, "new_revision": approved, "reason": reason,
            "added": [added["id"]],
        }])

        self.start()
        paths = self.repair_files()
        duplicate = self.add_check()
        self.assertEqual(duplicate.returncode, 0, duplicate.stdout + duplicate.stderr)
        self.assertEqual(self.repair_files(), paths)
        self.assertEqual(self.repo.head(), approved)
        self.assertEqual(self.marks(), ["compat", "compat", "boundary"])

    def test_add_check_requires_a_trusted_session_and_an_approved_binding(self):
        self.write_flow()
        self.start()
        original = self.repair_files()
        head = self.repo.head()

        untrusted = self.add_check(session=False)
        self.assertNotEqual(untrusted.returncode, 0, untrusted.stdout)
        self.assertEqual(self.repair_files(), original)

        for check_id in ("unregistered", "build"):
            with self.subTest(check_id=check_id):
                refused = self.add_check(check_id)
                self.assertNotEqual(refused.returncode, 0, refused.stdout)
                self.assertIn(check_id, refused.stdout + refused.stderr)
                self.assertEqual(self.repair_files(), original)

        self.assertEqual(self.repo.head(), head)
        self.assertEqual(self.marks(), [])
        self.assertIn("DONE f", self.run_flow("next"))

    def test_commit_hook_fallback_still_requires_approval_and_preserves_handoff(self):
        self.environment["FLOW_RELAY"] = "1"
        self.repo.set_status(TICKET, "open")
        self.write_flow()
        self.start()
        self.assertIn("BUILD %s 01" % TICKET, self.run_flow("next"))

        draft = self.add_check("boundary", "--reason", "Cover the approved version boundary.")
        approval = self.preview_digest(draft)
        hooks = Path(self.homes["CLAUDE_HOME"])
        hook = hooks / "post-commit"
        hook.write_bytes(b"#!/bin/sh\nprintf 'ran\\n' > .feature-flow/state/commit-hook-ran\n")
        hook.chmod(0o755)
        self.repo.git("config", "core.hooksPath", str(hooks))
        marker = self.repo.path(".feature-flow/state/commit-hook-ran")
        before = self.repo.head()

        automatic = self.add_check("boundary", "--approve", approval)
        self.assertNotEqual(automatic.returncode, 0, automatic.stdout)
        self.assertIn("post-commit hook", automatic.stdout)
        self.assertIn("git commit --only", automatic.stdout)
        self.assertEqual(self.repo.head(), before)
        self.assertFalse(marker.exists())

        self.repo.git("commit", "--only", "-m", "commit the reviewed flow with hooks", "--", FLOW)
        committed = self.repo.head()
        self.assertEqual(marker.read_text(encoding="utf-8"), "ran\n")

        stopped = self.run_flow("next", want=1)
        self.assertIn("--approve", stopped)
        self.assertEqual(self.progress()["checks"], [])
        self.assertEqual(self.marks(), [])

        accepted = self.add_check("boundary", "--approve", approval)
        self.assertEqual(accepted.returncode, 0, accepted.stdout + accepted.stderr)
        self.assertEqual(self.repo.head(), committed)
        self.assertRegex(accepted.stdout, r"(?m)^HANDOFF \S+ f " + re.escape(self.trust) + "$")
        self.assertEqual(self.progress()["checks"][0]["status"], "pending")
        self.assertEqual(self.marks(), [])
        self.start()

    def test_index_sync_preserves_a_competing_staged_flow(self):
        from types import SimpleNamespace
        from feature_flow.conductor.block_add_check import _sync_index
        from feature_flow.conductor.errors import Stop

        self.write_flow()
        parent = self.repo.head()
        self.write_flow(extra("new-check", "boundary"))
        self.repo.path(FLOW).write_text("separately staged work", encoding="utf-8")
        self.repo.git("add", "--", FLOW)
        with self.assertRaisesRegex(Stop, "cannot update the index"):
            _sync_index(SimpleNamespace(top=self.repo.dir), parent, self.repo.head())
        self.assertEqual(self.repo.git("show", ":" + FLOW), "separately staged work")

    def test_approval_respects_required_commit_signing(self):
        self.write_flow()
        self.start()
        draft = self.add_check("boundary", "--reason", "Cover the approved version boundary.")
        approval = self.preview_digest(draft)
        before = self.repo.head()
        files = self.repair_files()
        self.repo.git("config", "commit.gpgSign", "true")
        self.repo.git("config", "gpg.format", "openpgp")
        self.repo.git("config", "gpg.openpgp.program", str(self.repo.path("missing-gpg")))

        failed = self.add_check("boundary", "--approve", approval)
        self.assertNotEqual(failed.returncode, 0, failed.stdout)
        self.assertIn("missing-gpg", failed.stdout + failed.stderr)
        self.assertEqual(self.repo.head(), before)
        self.assertEqual(self.repair_files(), files)
        self.assertEqual(self.repo.git("diff", "--cached", "--name-only"), "")
        self.assertEqual(self.marks(), [])

        self.repo.git("config", "commit.gpgSign", "false")
        accepted = self.add_check("boundary", "--approve", approval)
        self.assertEqual(accepted.returncode, 0, accepted.stdout + accepted.stderr)
        self.assertIn("DONE f", accepted.stdout)
        self.assertEqual(self.repo.git("diff", "--name-only", before, self.repo.head()), FLOW)
        self.assertEqual(self.marks(), ["boundary"])

    def test_discard_restores_only_the_exact_unstaged_draft(self):
        self.write_flow()
        self.start()
        path = self.repo.path(FLOW)
        before = path.read_bytes()
        next_action = self.progress()["next_action"]
        draft = self.add_check("boundary", "--reason", "Cover the approved version boundary.")
        approval = self.preview_digest(draft)
        reviewed = path.read_bytes()

        self.repo.git("add", "--", FLOW)
        refused = self.add_check("boundary", "--discard", approval)
        self.assertNotEqual(refused.returncode, 0, refused.stdout)
        self.assertEqual(self.repo.git("diff", "--cached", "--name-only"), FLOW)
        self.assertEqual(path.read_bytes(), reviewed)
        self.repo.git("reset", "HEAD", "--", FLOW)

        changed = reviewed + b"\n"
        path.write_bytes(changed)
        refused = self.add_check("boundary", "--discard", approval)
        self.assertNotEqual(refused.returncode, 0, refused.stdout)
        self.assertEqual(path.read_bytes(), changed)
        path.write_bytes(reviewed)

        script = self.repo.path("verify_feature.py")
        committed = script.read_bytes() + b"\n# Preserve this intervening commit.\n"
        script.write_bytes(committed)
        self.repo.git("commit", "--only", "-m", "document verifier", "--", script.name)
        head = self.repo.head()
        work = committed + b"# Preserve these local changes too.\n"
        script.write_bytes(work)
        untracked = self.repo.path("notes.txt")
        untracked.write_text("Keep these notes.\n", encoding="utf-8")
        staged = self.repo.path("staged.txt")
        staged.write_text("Keep this file staged.\n", encoding="utf-8")
        self.repo.git("add", "--", staged.name)

        discarded = self.add_check("boundary", "--discard", approval)
        self.assertEqual(discarded.returncode, 0, discarded.stdout + discarded.stderr)
        self.assertIn("DISCARDED", discarded.stdout)
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(self.repo.head(), head)
        self.assertEqual(script.read_bytes(), work)
        self.assertEqual(untracked.read_text(encoding="utf-8"), "Keep these notes.\n")
        self.assertEqual(self.repo.git("diff", "--cached", "--name-only"), staged.name)
        self.assertEqual(self.repo.git("show", ":" + staged.name), "Keep this file staged.")
        self.assertEqual(self.progress()["next_action"], next_action)
        self.assertEqual(self.marks(), [])

    def test_interactive_add_check_can_be_declined_or_approved(self):
        self.write_flow()
        self.start()
        initial = self.repo.head()
        old_flow = self.repo.path(FLOW).read_bytes()
        reason = "Exercise the approved version boundary."
        terminal = Path(self.homes["CLAUDE_HOME"])
        (terminal / "sitecustomize.py").write_text(
            "import sys\nsys.stdin.isatty = sys.stdout.isatty = lambda: True\n", encoding="utf-8",
        )

        def interactive(answer):
            result = self.blocks_cli(
                "add-check", "f", "boundary", "--after", "tickets",
                input_text=reason + "\n" + answer + "\n", pythonpath=(terminal, ROOT),
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            return result.stdout

        declined = interactive("n")
        self.assertIn("Why does this check belong", declined)
        self.assertIn("Commit this exact change", declined)
        self.assertIn("APPROVAL ", declined)
        self.assertIn("DISCARDED", declined)
        self.assertEqual(self.repo.head(), initial)
        self.assertEqual(self.repo.path(FLOW).read_bytes(), old_flow)
        self.assertEqual(self.repo.porcelain(), "")
        self.assertEqual(self.marks(), [])
        self.assertIn("DONE f", self.run_flow("next"))

        self.start()
        accepted = interactive("yes")
        self.assertIn("Commit this exact change", accepted)
        self.assertIn("DONE f", accepted)
        self.assertEqual(self.repo.git("diff", "--name-only", initial, self.repo.head()), FLOW)
        self.assertEqual(self.marks(), ["boundary"])
        self.assertEqual(self.progress()["checks"][0]["reason"], reason)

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
        output = receipt["output"].replace("\\", "/")  # the check prints its folder the platform's way
        self.assertIn(lane.resolve().as_posix(), output)
        self.assertEqual(receipt["checkout"], lane.resolve().as_posix())

    def test_explicit_takeover_recovers_interrupted_intent(self):
        """An interrupted legacy call can be taken over once its conductor releases the lock."""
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
                self.assertEqual(result, "STOP another trusted conductor step is still running for f; "
                                         "wait and run --diagnose")
                self.assertFalse((folder / "flow-f.step").exists())
                self.assertEqual(self.progress()["checks"][0]["status"], "running")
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

    def test_truncated_check_output_cannot_pass(self):
        check = self.repo.path("verify_feature.py")
        check.write_text("print('x' * 70000)\nprint('HTTP/1.1 503 Unavailable')\n", encoding="utf-8")
        self.write_flow(extra("compatibility", "compat"))
        self.start()
        self.assertIn("Block Flow check compatibility failed", self.run_flow("next", want=1))
        row = self.progress()["checks"][0]
        self.assertEqual(row["status"], "failed")
        self.assertTrue(row["evidence"]["output_truncated"])
